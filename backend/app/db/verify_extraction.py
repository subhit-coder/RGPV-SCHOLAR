"""Exercise only the current disposable upload and roll back every application record."""

from uuid import UUID, uuid4

import pymupdf
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api.auth import identity
from app.auth.provider import Identity
from app.db import verify_storage
from app.db.migrate import VerificationError, require
from app.extraction import worker
from app.extraction.languages import directory, verify_models
from app.models.documents import IngestionJob

JOBS = "/v1/admin/ingestion-jobs"
WRITE = {"X-Scholar-Client": "web"}
DIGITAL = "Synthetic digital page"
SCAN = "Storage verification sample 12345"


def sample_pdf() -> bytes:
    with pymupdf.open() as source, pymupdf.open() as doc:
        paper = source.new_page(width=500, height=160)
        paper.insert_text((30, 70), SCAN, fontsize=22)
        image = paper.get_pixmap(dpi=180)
        page = doc.new_page(width=500, height=160)
        page.insert_text((30, 72), f"{DIGITAL} {uuid4()}")
        scan = doc.new_page(width=500, height=160)
        scan.insert_image(scan.rect, pixmap=image)
        require(not scan.get_text().strip(), "image_only_fixture")
        return doc.tobytes(deflate=True)


def exercise(
    conn: sa.Connection,
    storage: verify_storage.TestObject,
    browser: TestClient,
    vid: UUID,
    student: Identity,
    admin: Identity,
) -> None:
    engine = browser.app.state.db_engine
    job = conn.scalar(sa.select(IngestionJob.id).where(IngestionJob.document_version_id == vid))
    require(isinstance(job, UUID), "fixture_job")
    conn.exec_driver_sql("GRANT scholar_worker TO postgres WITH SET TRUE")
    conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")

    def expire_fixture():
        conn.exec_driver_sql("RESET ROLE")
        conn.execute(
            sa.update(IngestionJob)
            .where(IngestionJob.id == job, IngestionJob.document_version_id == vid)
            .values(lease_until=sa.text("clock_timestamp()-interval '1 second'"))
        )
        conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")

    first = worker.claim(engine, job)
    require(first and first.attempt == 1 and first.ticket_id == storage.created, "first_lease")
    require(worker.claim(engine, job) is None, "exclusive_lease")
    require(worker.fail(engine, first, "storage_error") == "queued", "backoff")
    require(worker.claim(engine, job) is None, "early_retry")
    expire_fixture()
    second = worker.claim(engine, job)
    require(second and second.attempt == 2, "delayed_retry")
    expire_fixture()
    third = worker.claim(engine, job)
    require(third and third.attempt == 3, "reclaim_expired")
    require(worker.save(engine, second, []) == "stale", "expired_save")
    require(worker.fail(engine, second, "worker_error") == "stale", "expired_failure")
    try:
        worker.save(engine, third, [])
    except sa.exc.DataError as exc:
        require(exc.orig.sqlstate == "22023", "invalid_batch_error")
    else:
        raise VerificationError("accepted_incomplete_batch")
    require(worker.fail(engine, third, "storage_error") == "failed", "retry_limit")
    require(worker.claim(engine, job) is None, "terminal_job_claimed")
    print("Exclusive claim, backoff, expiry, stale attempts and batch rejection passed.")

    conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
    pages_url = f"{verify_storage.BASE}/{vid}/pages"
    retry_url = f"{JOBS}/{job}/retry"
    browser.app.dependency_overrides[identity] = lambda: student
    require(browser.get(JOBS).status_code == 403, "student_jobs")
    require(browser.post(retry_url, headers=WRITE).status_code == 403, "student_retry")
    browser.app.dependency_overrides[identity] = lambda: admin
    require(browser.get(pages_url).json()["items"] == [], "no_partial_pages")
    require(browser.post(retry_url, headers=WRITE).status_code == 202, "admin_retry")
    require(browser.post(retry_url, headers=WRITE).status_code == 409, "duplicate_retry")
    conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")
    status = worker.process_one(engine, storage, only_job=job)
    require(status == "review_required", "worker_result_" + status)
    require(worker.claim(engine, job) is None, "completed_claimed")
    conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
    result = browser.get(JOBS, params={"document_version_id": str(vid), "state": "review_required"})
    require(result.status_code == 200, "job_lookup")
    jobs = result.json()["items"]
    require(
        len(jobs) == 1
        and jobs[0]["attempts"] == 4
        and jobs[0]["page_count"] == 2
        and jobs[0]["error_code"] is None
        and jobs[0]["lease_until"] is None,
        "job_status",
    )
    response = browser.get(pages_url)
    require(
        response.status_code == 200 and response.headers["cache-control"] == "no-store",
        "private_pages",
    )
    rows = response.json()["items"]
    require(
        [p["page_number"] for p in rows] == [1, 2]
        and all(p["document_version_id"] == str(vid) for p in rows),
        "page_references",
    )
    require(not rows[0]["used_ocr"] and DIGITAL in rows[0]["cleaned_text"], "digital_text")
    require(rows[1]["used_ocr"] and SCAN in rows[1]["cleaned_text"], "scan_text")
    require(
        browser.get(pages_url, params={"page_number": 2}).json()["items"] == rows[1:], "page_filter"
    )
    require(browser.get(pages_url, params={"limit": 1}).json()["has_more"], "page_limit")
    require(browser.post(retry_url, headers=WRITE).status_code == 409, "overwrite_protection")
    browser.app.dependency_overrides[identity] = lambda: student
    require(browser.get(pages_url).status_code == 403, "student_pages")
    conn.scalar(
        sa.text("SELECT scholar.start_request(:uid,:sid)"),
        {"uid": student.user_id, "sid": student.session_id},
    )
    require(
        not conn.scalar(
            sa.text(
                "SELECT EXISTS(SELECT 1 FROM scholar.admin_extracted_pages "
                "WHERE document_version_id=:vid)"
            ),
            {"vid": vid},
        ),
        "student_sql_pages",
    )
    conn.exec_driver_sql("RESET ROLE")
    require(
        conn.scalar(
            sa.text("""
        SELECT count(*) FROM scholar.audit_logs WHERE
            (target_id=:vid AND action='extraction.review_required'
             AND details->>'ocr_pages'='1')
            OR (target_id=:job AND action='extraction.retry' AND actor_id=:uid)
    """),
            {"job": job, "vid": vid, "uid": admin.user_id},
        )
        == 2,
        "extraction_audit",
    )
    require(
        conn.scalar(
            sa.text("""
        SELECT review_status='draft' AND publication_status='unpublished'
        FROM scholar.document_versions WHERE id=:vid
    """),
            {"vid": vid},
        ),
        "unpublished",
    )
    print("Admin retry, digital and scanned pages, references, privacy and draft audit passed.")


def main() -> int:
    try:
        verify_models(directory())
    except OSError, ValueError:
        print("Check OCR models before the temporary upload.")
        return 2
    return verify_storage.main(data=sample_pdf(), expected_pages=2, exercise=exercise)


if __name__ == "__main__":
    raise SystemExit(main())
