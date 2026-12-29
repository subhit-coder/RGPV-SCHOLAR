"""Development-only academic release checks. No Storage calls or permanent test records."""

from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api.auth import identity
from app.core.config import Settings
from app.db.migrate import VerificationError, require
from app.db.session import build_engine
from app.db.verify_admin import SavepointEngine, fixture_identity
from app.main import create_app
from app.models.activity import AuditLog
from app.models.catalog import Branch, Semester, Subject, SyllabusVersion, Topic, Unit, UserRole
from app.models.documents import (
    Document,
    DocumentPage,
    DocumentVersion,
    IngestionJob,
    ReviewEvent,
    UploadTicket,
)
from app.review.repository import WRITE

BASE = "/v1/review/documents"
ADMIN = "/v1/admin/documents"
CHECK = {"checked": True}
APPROVE = {"content_verified": True, "rights_verified": True, "evidence_reference": "TEST-ONLY"}
REASON = {"note": "Synthetic rollback fixture only"}


def fixture(conn: sa.Connection, kind: str, texts: list[str]) -> UUID:
    ticket = uuid4()
    digest = uuid4().hex * 2
    parent = conn.scalar(
        sa.insert(Document).values(kind=kind, title="Synthetic review only").returning(Document.id)
    )
    doc = conn.scalar(
        sa.insert(DocumentVersion)
        .values(
            document_id=parent,
            revision=1,
            storage_key=f"pdf/{ticket}.pdf",
            sha256=digest,
            rights="Synthetic rollback fixture",
        )
        .returning(DocumentVersion.id)
    )
    conn.execute(
        sa.insert(UploadTicket).values(
            id=ticket,
            sha256=digest,
            metadata_digest=b"test",
            byte_size=1024,
            page_count=len(texts),
            document_version_id=doc,
            completed_at=sa.func.now(),
        )
    )
    conn.execute(
        sa.insert(IngestionJob).values(
            document_version_id=doc,
            idempotency_key=f"extract:{doc}",
            state="review_required",
            attempts=1,
        )
    )
    conn.execute(
        sa.insert(DocumentPage),
        [
            dict(document_version_id=doc, page_number=n, raw_text=t, cleaned_text=t, used_ocr=True)
            for n, t in enumerate(texts, 1)
        ],
    )
    return doc


def verify_review(conn: sa.Connection) -> None:
    marker = uuid4()
    outer = conn.begin_nested()
    try:
        conn.exec_driver_sql("GRANT scholar_api TO postgres WITH SET TRUE")
        student, reviewer, admin = [
            fixture_identity(conn, role) for role in ("student", "reviewer", "admin")
        ]
        source = fixture(conn, "syllabus", ["Synthetic OCR err0r", ""])
        paper = fixture(conn, "exam", ["Synthetic question text"])
        notes = fixture(conn, "notes", ["Synthetic note"])
        branch = conn.scalar(
            sa.insert(Branch)
            .values(code=f"TEST-{marker.hex}", name="Synthetic")
            .returning(Branch.id)
        )
        subject = conn.scalar(
            sa.insert(Subject)
            .values(code=f"TEST-{marker.hex}", name="Synthetic")
            .returning(Subject.id)
        )
        semester = conn.scalar(sa.select(Semester.id).limit(1))
        if semester is None:
            semester = conn.scalar(sa.insert(Semester).values(number=1).returning(Semester.id))
        conn.execute(
            sa.insert(SyllabusVersion).values(
                id=marker,
                scheme="Synthetic rollback",
                subject_id=subject,
                branch_id=branch,
                semester_id=semester,
            )
        )
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        settings = Settings(
            app_env="test",
            _env_file=None,
            supabase_db_user=None,
            supabase_db_host=None,
            supabase_db_password=None,
            supabase_db_ca=None,
            supabase_publishable_key=None,
            supabase_storage_key=None,
        )
        app = create_app(settings)
        catalog = f"/v1/catalog/versions/{marker}"
        preview = f"/v1/admin/versions/{marker}/publication"
        root = f"{BASE}/{source}"
        revisions = {source: 0, paper: 0, notes: 0}
        current = student
        with TestClient(app, raise_server_exceptions=False) as browser:
            app.state.db_engine = SavepointEngine(conn)

            def request(path, expected=200, body=None, method=None):
                result = browser.request(
                    method or ("POST" if body else "GET"),
                    path,
                    headers={"X-Scholar-Client": "web"},
                    json=body,
                )
                label = path.split("?")[0].split("/")[-1]
                if label not in {
                    "documents",
                    "pages",
                    "source",
                    "approve",
                    "reject",
                    "reopen",
                    "publish",
                    "withdraw",
                    "publication",
                    "history",
                    "questions",
                }:
                    label = "item"
                require(
                    result.status_code == expected,
                    f"review_{label}_expected_{expected}_got_{result.status_code}",
                )
                return result.json()

            def decide(doc, step, body, expected=200, revision=None):
                prefix = ADMIN if step in {"publish", "withdraw"} else BASE
                value = request(
                    f"{prefix}/{doc}/{step}",
                    expected,
                    {"review_revision": revisions[doc] if revision is None else revision, **body},
                )
                if expected == 200:
                    require(value["review_revision"] > revisions[doc], "advance_revision")
                    revisions[doc] = value["review_revision"]
                return value

            request(BASE, 401)
            app.dependency_overrides[identity] = lambda: current
            request(BASE, 403)
            request(root + "/source", 403)
            request(catalog, 404)
            require(
                not conn.scalar(sa.text("SELECT EXISTS(SELECT 1 FROM scholar.review_pages)")),
                "student_projection",
            )
            try:
                with conn.begin_nested():
                    conn.scalar(
                        WRITE,
                        {"doc": source, "operation": "reject", "expected": 0, "fields": REASON},
                    )
            except sa.exc.DBAPIError as exc:
                require(exc.orig.sqlstate == "42501", "student_sql_denial")
            else:
                raise VerificationError("student_command")
            current = reviewer
            document = request(f"{BASE}?id={source}")["items"][0]
            require(
                document["pages_checked"] == 0
                and "sha256" not in document
                and "ticket_id" not in document,
                "private_metadata",
            )
            decide(source, "pages/1", {**CHECK, "corrected_text": "Synthetic OCR correction"})
            decide(source, "pages/1", CHECK, 409, 0)
            decide(source, "approve", APPROVE, 409)
            decide(source, "reject", REASON)
            decide(source, "reopen", REASON)
            decide(source, "pages/2", CHECK)
            first = request(root + "/pages?page_number=1")["items"][0]
            require(
                first["raw_text"] == first["cleaned_text"] == "Synthetic OCR err0r"
                and first["effective_text"] == "Synthetic OCR correction",
                "ocr_provenance",
            )
            approved = decide(source, "approve", APPROVE)
            require(
                approved["review_status"] == "approved"
                and approved["publication_status"] == "unpublished",
                "private_approval",
            )
            decide(source, "pages/1", CHECK, 409)
            scope = {"scope_verified": True, "syllabus_version_id": str(marker)}
            decide(source, "publish", {**scope, "outline_token": "0" * 64}, 403)
            request(catalog, 404)
            print(
                "Page review, stale conflict, rejection, reopening and role separation passed.",
                flush=True,
            )
            current = admin
            old = request(f"/v1/admin/versions?id={marker}")["items"][0]
            request(
                f"/v1/admin/versions/{marker}",
                200,
                {"revision": old["revision"], "document_version_id": str(source)},
                "PATCH",
            )
            empty = request(preview)
            require(not empty["complete"], "empty_outline")
            decide(source, "publish", {**scope, "outline_token": empty["outline_token"]}, 409)
            conn.exec_driver_sql("RESET ROLE")
            unit = conn.scalar(
                sa.insert(Unit)
                .values(syllabus_version_id=marker, number=1, title="Synthetic unit")
                .returning(Unit.id)
            )
            topic = conn.scalar(
                sa.insert(Topic)
                .values(unit_id=unit, position=1, title="Synthetic topic")
                .returning(Topic.id)
            )
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            old_token = request(preview)["outline_token"]
            conn.exec_driver_sql("RESET ROLE")
            conn.execute(sa.update(Topic).where(Topic.id == topic).values(title="Changed topic"))
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            decide(source, "publish", {**scope, "outline_token": old_token}, 409)
            release = {**scope, "outline_token": request(preview)["outline_token"]}
            result = decide(source, "publish", release)
            require(result["publication_status"] == "published", "published")
            active_token = request(preview)["outline_token"]
            current = student
            outline = request(catalog)
            require(
                outline["units"][0]["topics"][0]["title"] == "Changed topic"
                and "rights" not in outline["source"],
                "student_outline",
            )
            request(root + "/history", 403)
            current = reviewer
            require(request(root + "/history")["items"][0]["action"] == "publish", "history")
            decide(paper, "pages/1", CHECK)
            exam = {
                "subject_id": str(subject),
                "session_label": "Synthetic session",
                "exam_type": "Test",
                "questions": [
                    {
                        "number": "1",
                        "page_number": 1,
                        "unit_ids": [str(uuid4())],
                        "approved_text": "Synthetic question text",
                        "raw_excerpt": "Synthetic question text",
                    }
                ],
            }
            checked = {**APPROVE, "syllabus_version_id": str(marker), "exam": exam}
            decide(paper, "approve", checked, 409)
            require(request(f"{BASE}/{paper}/questions")["items"] == [], "no_partial_exam")
            exam["questions"][0]["unit_ids"] = [str(unit)]
            decide(paper, "approve", checked)
            question = request(f"{BASE}/{paper}/questions")["items"][0]
            require(
                question["marks"] is None
                and question["session_date"] is None
                and question["unit_ids"] == [str(unit)],
                "unit_and_unknown_marks",
            )
            current = admin
            decide(paper, "publish", {**scope, "outline_token": active_token})
            decide(paper, "withdraw", REASON)
            verify_notes(conn, notes, marker, active_token, reviewer, admin)
            decide(source, "withdraw", REASON)
            current = student
            request(catalog, 404)
            conn.exec_driver_sql("RESET ROLE")
            require(
                conn.scalar(sa.select(SyllabusVersion.status).where(SyllabusVersion.id == marker))
                == "withdrawn",
                "scope_withdrawal",
            )
            require(
                conn.scalar(
                    sa.select(sa.func.count())
                    .select_from(AuditLog)
                    .where(AuditLog.target_id == source, AuditLog.action.like("review.%"))
                )
                == 7,
                "exact_decision_audit",
            )
            conn.execute(sa.delete(UserRole).where(UserRole.user_id == reviewer.user_id))
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            current = reviewer
            request(f"{BASE}/{notes}/pages", 403)
            print(
                "Preview change, student visibility, exam mapping, withdrawal and audit passed.",
                flush=True,
            )
    finally:
        outer.rollback()
    require(
        not conn.scalar(sa.select(SyllabusVersion.id).where(SyllabusVersion.id == marker))
        and not conn.scalar(
            sa.select(ReviewEvent.id).where(
                ReviewEvent.document_version_id.in_([source, paper, notes])
            )
        )
        and not conn.scalar(sa.select(DocumentVersion.id).where(DocumentVersion.id == source)),
        "review_rollback",
    )
    print("Academic review fixtures rolled back.", flush=True)


def verify_notes(conn, notes, marker, token, reviewer, admin) -> None:
    """Check scope and actor enforcement directly at the database boundary."""

    def bind(user):
        require(
            conn.scalar(
                sa.text("SELECT scholar.start_request(:uid,:sid)"),
                {"uid": user.user_id, "sid": user.session_id},
            ),
            "notes_identity",
        )

    def submit(action, revision, fields, denied=None):
        try:
            with conn.begin_nested():
                result = conn.scalar(
                    WRITE,
                    {"doc": notes, "operation": action, "expected": revision, "fields": fields},
                )
        except sa.exc.DBAPIError as exc:
            if denied is None:
                raise
            require(exc.orig.sqlstate == denied, "unexpected_notes_denial")
            return None
        require(denied is None and result > revision, "notes_eligibility")
        return result

    bind(reviewer)
    page = submit("page", 0, {"page_number": 1, **CHECK})
    submit("approve", page, APPROVE, "P0001")
    scope = {"syllabus_version_id": str(marker)}
    submit("approve", page, {**scope, **APPROVE, "rights_verified": False}, "22023")
    approved = submit("approve", page, {**scope, **APPROVE})
    release = {**scope, "scope_verified": True, "outline_token": token}
    submit("publish", approved, release, "42501")
    bind(admin)
    published = submit("publish", approved, release)
    submit("withdraw", published, REASON)
    print("Scoped notes, missing rights, SQL role enforcement and withdrawal passed.", flush=True)


def main() -> int:
    settings = Settings()
    if settings.app_env != "development":
        return 2
    engine = build_engine(settings)
    if engine is None:
        return 2
    try:
        with engine.begin() as conn:
            verify_review(conn)
    except VerificationError as exc:
        print(f"Verification failed: {exc}")
        return 1
    except sa.exc.SQLAlchemyError as exc:
        print("Review check failed:", getattr(getattr(exc, "orig", None), "sqlstate", None))
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
