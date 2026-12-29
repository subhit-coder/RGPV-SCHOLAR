"""Exercise targeted local inference and actual pgvector writes in one rollback fixture."""

from time import monotonic
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api.auth import identity
from app.core.config import Settings
from app.db.migrate import VerificationError, require
from app.db.session import build_engine
from app.db.verify_admin import SavepointEngine, fixture_identity
from app.db.verify_review import APPROVE, fixture
from app.indexing import worker
from app.main import create_app
from app.models.activity import UsageLog
from app.models.catalog import Branch, Semester, Subject, SyllabusVersion, Topic, Unit
from app.models.documents import DocumentChunk, DocumentVersion, IndexPlan, IngestionJob
from app.review.repository import WRITE

BASE = "/v1/admin/index-jobs"


def verify_index(conn: sa.Connection) -> None:
    marker = uuid4()
    test = conn.begin_nested()
    try:
        conn.exec_driver_sql("GRANT scholar_api,scholar_worker TO postgres WITH SET TRUE")
        admin = fixture_identity(conn, "admin")
        student = fixture_identity(conn, "student")
        reviewer = fixture_identity(conn, "reviewer")
        corrected = "Synthetic corrected text for this topic. " * 65 + "End."
        second = "Synthetic second page. यह एक अभ्यास है।"
        source = fixture(conn, "syllabus", ["Synthetic OCR err0r", second])
        code = "TEST-" + marker.hex.upper()

        def insert(model, **values):
            return conn.scalar(sa.insert(model).values(**values).returning(model.id))

        branch = insert(Branch, code=code, name="Synthetic")
        subject = insert(Subject, code=code, name="Synthetic")
        semester = conn.scalar(sa.select(Semester.id).limit(1)) or insert(Semester, number=1)
        scope = insert(
            SyllabusVersion,
            scheme=code,
            branch_id=branch,
            subject_id=subject,
            semester_id=semester,
            document_version_id=source,
        )
        unit = insert(Unit, syllabus_version_id=scope, number=1, title="Synthetic unit")
        topic = insert(Topic, unit_id=unit, position=1, title="Synthetic topic")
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
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        with TestClient(app, raise_server_exceptions=False) as client:
            engine = SavepointEngine(conn)
            app.state.db_engine = engine
            current = admin
            app.dependency_overrides[identity] = lambda: current
            route = f"/v1/admin/documents/{source}/index-jobs"
            preview = client.get(f"/v1/admin/versions/{scope}/publication")
            require(preview.status_code == 200, "index_preview")
            data = dict(
                syllabus_version_id=str(scope),
                review_revision=0,
                outline_token=preview.json()["outline_token"],
                sections=[
                    dict(
                        page_number=1,
                        start_char=0,
                        end_char=len(corrected),
                        unit_id=str(unit),
                        topic_id=str(topic),
                    ),
                    dict(page_number=2, start_char=10, end_char=len(second), unit_id=str(unit)),
                ],
            )

            def queue(status=202, **changes):
                reply = client.post(
                    route, json={**data, **changes}, headers={"X-Scholar-Client": "web"}
                )
                require(
                    reply.status_code == status, f"index_expected_{status}_got_{reply.status_code}"
                )
                return reply.json()

            queue(409)
            for excluded in (student, reviewer):
                current = excluded
                queue(403)
            current = admin
            require(
                conn.scalar(
                    sa.text("SELECT scholar.start_request(:u,:s)"),
                    {"u": reviewer.user_id, "s": reviewer.session_id},
                ),
                "reviewer_session",
            )
            for action, fields in [
                ("page", dict(checked=True, page_number=1, corrected_text=corrected)),
                ("page", dict(checked=True, page_number=2)),
                ("approve", APPROVE),
            ]:
                data["review_revision"] = conn.scalar(
                    WRITE,
                    dict(
                        doc=source,
                        expected=data["review_revision"],
                        operation=action,
                        fields=fields,
                    ),
                )
            queue(409, sections=[{**data["sections"][0], "topic_id": str(uuid4())}])
            queue(409, outline_token="0" * 64)
            info = queue()
            job = UUID(info["id"])
            require(
                info["state"] == "queued"
                and info["dimensions"] == 384
                and queue()["generation"] == info["generation"],
                "idempotent_index",
            )
            conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")
            first = worker.claim(engine, job)
            require(
                first
                and first["sections"][0]["body"] == corrected
                and first["sections"][1]["body"] == second[10:],
                "verified_slice",
            )
            require(worker.claim(engine, job) is None, "index_lock")
            require(worker.fail(engine, first, "worker_error") == "queued", "index_backoff")
            require(worker.claim(engine, job) is None, "index_early_claim")
            conn.exec_driver_sql("RESET ROLE")
            conn.execute(
                sa.update(IngestionJob)
                .where(IngestionJob.id == job)
                .values(lease_until=sa.text("clock_timestamp()-interval '1 second'"))
            )
            conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")
            status = worker.process_one(engine, job)
            require(status == "completed", "index_worker_" + status)
            require(worker.finish(engine, first, [], 0) == "stale", "late_index_result")
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            url = f"{BASE}/{job}/chunks"
            current = student
            require(client.get(url).status_code == 403, "private_index")
            current = admin
            state = client.get(BASE, params={"id": str(job)}).json()["items"][0]
            require(state["state"] == "completed" and state["attempts"] == 2, "index_completed")
            chunks = client.get(url).json()["items"]
            require(len(chunks) == state["chunk_count"] and len(chunks) >= 3, "index_chunks")
            for n, row in enumerate(chunks):
                page = (corrected, second)[row["page_number"] - 1]
                require(
                    row["ordinal"] == n
                    and "vector" not in row
                    and row["body"] == page[row["start_char"] : row["end_char"]]
                    and row["unit_id"] == str(unit)
                    and row["topic_id"] == (str(topic) if row["page_number"] == 1 else None),
                    "citation_alignment",
                )
            stats = sa.text("""
                SELECT count(*),min(extensions.vector_dims(e.embedding)),
                    max(abs(extensions.vector_norm(e.embedding)-1.0))
                FROM scholar.embeddings e JOIN scholar.chunk_spans c ON c.chunk_id=e.chunk_id
                WHERE c.job_id=:job
            """)
            conn.exec_driver_sql("RESET ROLE")
            num, dim, error = conn.execute(stats, {"job": job}).one()
            require(num == len(chunks) and dim == 384 and error < 1e-4, "stored_vectors")
            require(
                conn.scalar(
                    sa.select(UsageLog.tokens_in).where(
                        UsageLog.request_id == UUID(info["generation"])
                    )
                )
                == sum(c["tokens"] for c in chunks),
                "recorded_tokens",
            )
            print(
                f"Real local embeddings stored: {num} chunks, {dim} dimensions. "
                "Corrected text, citations, scope, normalization and token usage passed.",
                flush=True,
            )
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            replacement = queue(replace_generation=info["generation"])
            require(replacement["generation"] != info["generation"], "new_generation")
            queue(409, replace_generation=info["generation"])
            conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")
            next_job = worker.claim(engine, job)
            bad = [dict(section_number=0, start_char=0, end_char=40, tokens=20, vector=[0] * 384)]
            try:
                worker.finish(engine, next_job, bad, 1)
            except sa.exc.DataError as exc:
                require(exc.orig.sqlstate == "22023", "vector_denial")
            else:
                raise VerificationError("bad_vector_accepted")
            conn.exec_driver_sql("RESET ROLE")
            require(conn.execute(stats, {"job": job}).one()[0] == num, "reindex_rollback")
            conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")
            start = monotonic()
            vectors = worker.infer(next_job["sections"])
            elapsed = int((monotonic() - start) * 1000)
            require(
                worker.finish(engine, next_job, vectors, elapsed) == "completed", "replace_index"
            )
            conn.exec_driver_sql("RESET ROLE")
            require(conn.execute(stats, {"job": job}).one()[0] == num, "replace_count")
            require(
                not conn.scalar(
                    sa.select(DocumentChunk.id).where(
                        DocumentChunk.id.in_([UUID(c["id"]) for c in chunks])
                    )
                ),
                "old_index_present",
            )
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            queue(replace_generation=replacement["generation"])
            conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")
            last_job = worker.claim(engine, job)
            conn.exec_driver_sql("RESET ROLE")
            conn.execute(
                sa.update(DocumentVersion)
                .where(DocumentVersion.id == source)
                .values(publication_status="withdrawn")
            )
            conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")
            require(
                worker.finish(engine, last_job, vectors, elapsed) == "failed", "withdrawal_guard"
            )
            conn.exec_driver_sql("RESET ROLE")
            require(
                conn.scalar(sa.select(IngestionJob.error_code).where(IngestionJob.id == job))
                == "source_changed",
                "source_changed",
            )
            print(
                "Stale lease, vector rollback, valid replacement and withdrawal passed.",
                flush=True,
            )
    finally:
        test.rollback()
    require(
        not conn.scalar(sa.select(IndexPlan.job_id).where(IndexPlan.job_id == job))
        and not conn.scalar(
            sa.select(DocumentChunk.id).where(DocumentChunk.document_version_id == source)
        )
        and not conn.scalar(
            sa.select(UsageLog.id).where(UsageLog.request_id == UUID(info["generation"]))
        ),
        "index_cleanup",
    )
    print("Indexing fixture rollback confirmed.", flush=True)


def main() -> int:
    settings = Settings()
    if settings.app_env != "development":
        return 2
    engine = build_engine(settings)
    if engine is None:
        return 2
    try:
        with engine.begin() as conn:
            verify_index(conn)
    except VerificationError as exc:
        print("Index check failed", exc)
        return 1
    except sa.exc.SQLAlchemyError as exc:
        print("Database check failed", getattr(getattr(exc, "orig", None), "sqlstate", None))
        return 1
    except Exception as exc:
        print("Index check interrupted", type(exc).__name__)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
