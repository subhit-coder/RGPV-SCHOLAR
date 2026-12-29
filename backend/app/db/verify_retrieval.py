"""Measure student search on synthetic reviewed pages inside a rollback-only savepoint."""

import argparse
import traceback
from statistics import median
from time import monotonic
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.auth import identity
from app.api.indexing import REQUEST
from app.core.config import Settings
from app.db.migrate import VerificationError, require
from app.db.session import build_engine
from app.db.verify_admin import SavepointEngine, fixture_identity
from app.db.verify_answers import check_usage, measure_answers
from app.db.verify_review import APPROVE, REASON, fixture
from app.indexing import assets, worker
from app.main import create_app
from app.models.activity import UsageLog
from app.models.catalog import Branch, Semester, Subject, SyllabusVersion, Topic, Unit
from app.models.documents import DocumentChunk, DocumentVersion, IndexPlan, IngestionJob
from app.rag.chain import Outcome
from app.rag.schemas import Question
from app.rag.service import finish
from app.retrieval.evaluate import dataset, evaluate
from app.retrieval.schemas import Passage
from app.retrieval.service import RETRIEVE
from app.review.repository import WRITE

ROUTE = "/v1/retrieval/search"


def verify_retrieval(
    conn: sa.Connection,
    *,
    answers: bool = False,
    routing: bool = False,
    chat: bool = False,
    vision: bool = False,
) -> None:
    outer = conn.begin_nested()
    answer_ids = []
    try:
        conn.exec_driver_sql("GRANT scholar_api,scholar_worker TO postgres WITH SET TRUE")
        admin, reviewer, student, evaluator = [
            fixture_identity(conn, role) for role in ("admin", "reviewer", "student", "student")
        ]
        engine = SavepointEngine(conn)
        answer_users = [fixture_identity(conn, "student") for _ in range(3)] if answers else []
        pages = dataset()["pages"]
        source = fixture(conn, "syllabus", pages)
        notes = fixture(conn, "notes", [pages[0]])
        code = "TEST-" + uuid4().hex.upper()

        def insert(model, **values):
            return conn.scalar(sa.insert(model).values(**values).returning(model.id))

        branch = insert(Branch, code=code, name="Synthetic")
        subject = insert(Subject, code=code, name="Synthetic")
        semester = conn.scalar(sa.select(Semester.id).where(Semester.number == 5))
        scope = insert(
            SyllabusVersion,
            scheme=code,
            branch_id=branch,
            subject_id=subject,
            semester_id=semester or insert(Semester, number=5),
            document_version_id=source,
        )
        units = [
            insert(Unit, syllabus_version_id=scope, number=i, title=f"Test unit {i}")
            for i in (1, 2)
        ]
        topics = [
            insert(Topic, unit_id=units[i // 5], position=i % 5 + 1, title=f"Test topic {i}")
            for i in range(len(pages))
        ]
        revisions = {source: 0, notes: 0}

        def bind(user):
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            require(
                conn.scalar(
                    sa.text("SELECT scholar.start_request(:u,:s)"),
                    dict(u=user.user_id, s=user.session_id),
                ),
                "retrieval_session",
            )

        def decision(doc, action, fields):
            revisions[doc] = conn.scalar(
                WRITE,
                dict(
                    doc=doc,
                    expected=revisions[doc],
                    operation=action,
                    fields=fields,
                ),
            )

        def index(doc, texts):
            bind(reviewer)
            parts = []
            for n, body in enumerate(texts):
                decision(doc, "page", dict(checked=True, page_number=n + 1))
                parts.append(
                    dict(
                        page_number=n + 1,
                        start_char=0,
                        end_char=len(body),
                        unit_id=str(units[n // 5]),
                        topic_id=str(topics[n]),
                    )
                )
            fields = {} if doc == source else {"syllabus_version_id": str(scope)}
            decision(doc, "approve", {**APPROVE, **fields})
            bind(admin)
            token = conn.scalar(
                sa.text(
                    "SELECT outline_token FROM scholar.admin_publication_preview WHERE id=:scope"
                ),
                dict(scope=scope),
            )
            job = conn.scalar(
                REQUEST,
                dict(
                    doc=doc,
                    scope=scope,
                    expected=revisions[doc],
                    token=token,
                    parts=parts,
                    generation=None,
                ),
            )
            conn.exec_driver_sql("SET LOCAL ROLE scholar_worker")
            require(worker.process_one(engine, job) == "completed", "retrieval_index")
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            return job, dict(
                syllabus_version_id=str(scope), scope_verified=True, outline_token=token
            )

        job, release = index(source, pages)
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
        current = student

        def select_answer_user(index):
            nonlocal current
            current = answer_users[index]

        app.dependency_overrides[identity] = lambda: current
        selection = dict(
            branch_id=str(branch),
            semester=5,
            subject_id=str(subject),
            syllabus_version_id=str(scope),
            question=pages[0],
        )
        with TestClient(app, raise_server_exceptions=False) as client:
            app.state.db_engine = engine

            attempt = 0

            def search(expected=200, **params):
                nonlocal attempt
                attempt += 1
                res = client.post(ROUTE, json={**selection, **params})
                require(
                    res.status_code == expected,
                    f"retrieval_attempt_{attempt}_expected_{expected}_got_{res.status_code}",
                )
                if expected != 200:
                    return []
                data = res.json()
                results = data["items"]
                require(
                    data["status"] == ("matched" if results else "insufficient_evidence"),
                    "retrieval_status",
                )
                require(len(results) <= params.get("top_k", 5), "retrieval_limit")
                previous = 1
                for item in results:
                    page = item["page_number"]
                    require(
                        0.8 <= item["score"] <= previous
                        and item["syllabus_version_id"] == str(scope)
                        and item["document_revision"] == 1
                        and item["document_version_id"]
                        == str(notes if item["kind"] == "notes" else source)
                        and item["unit_id"] == str(units[(page - 1) // 5])
                        and item["topic_id"] == str(topics[page - 1])
                        and item["body"] == pages[page - 1][item["start_char"] : item["end_char"]]
                        and not {"embedding", "storage_key", "reviewed_by"}.intersection(item),
                        "retrieval_citations",
                    )
                    previous = item["score"]
                return results

            search(404)
            bind(admin)
            decision(source, "publish", release)
            if chat or vision:

                def switch(person):
                    nonlocal current
                    current = person

                def withdraw():
                    bind(admin)
                    decision(source, "withdraw", REASON)

                if vision:
                    from app.db.verify_vision import measure_vision

                    measure_vision(
                        conn, client, selection, source, student, evaluator, switch, withdraw
                    )
                else:
                    from app.db.verify_chat import measure_chat

                    measure_chat(conn, client, scope, student, evaluator, switch, withdraw)
                return  # The outer fixture rolls back in the finally block.
            if routing:
                from app.db.verify_routing import measure_routing

                measure_routing(conn, client, selection, source, units, admin, reviewer, student)
            for invalid in (
                dict(branch_id=str(uuid4())),
                dict(semester=4),
                dict(subject_id=str(uuid4())),
                dict(syllabus_version_id=str(uuid4())),
                dict(unit_id=str(units[1]), topic_id=str(topics[0])),
            ):
                search(404, **invalid)

            current = evaluator
            timings = []

            def lookup(question):
                started = monotonic()
                items = search(question=question)
                timings.append(round(1000 * (monotonic() - started)))
                return [item["page_number"] for item in items]

            metrics = evaluate(lookup)
            print(
                f"TestClient search ms including savepoints, n={len(timings)} "
                f"cold={timings[0]} median={median(timings)} max={max(timings)}",
                flush=True,
            )
            require(metrics["top1_hits"] > 0, "retrieval_no_hits")
            if answers:
                answer_ids = measure_answers(client, selection, source, select_answer_user)
            current = student
            target = dict(unit_id=str(units[0]), topic_id=str(topics[0]), top_k=1)
            exact = search(**target)
            require(len(exact) == 1 and exact[0]["page_number"] == 1, "retrieval_topic")
            scoped = search(question=pages[-1], unit_id=str(units[1]))
            require(scoped and all(x["unit_number"] == 2 for x in scoped), "retrieval_unit")
            require(not search(source_kind="exam"), "retrieval_kind")
            chunk = UUID(exact[0]["chunk_id"])

            # Exercise the database boundary independently of HTTP validation.
            params = dict(
                branch_id=branch,
                semester=5,
                subject_id=subject,
                syllabus_version_id=scope,
                unit_id=None,
                topic_id=None,
                source_kind=None,
                top_k=5,
                embedding=[1.0] + [0.0] * 383,
                revision=assets.REVISION,
                request_id=uuid4(),
                tokens=5,
                elapsed=0,
            )
            bind(student)
            require(
                conn.scalar(RETRIEVE, params | {"branch_id": uuid4()}) is None,
                "database_scope",
            )
            for invalid in (
                dict(revision="incompatible"),
                dict(embedding=[1.0]),
                dict(embedding=[0.0] * 384),
                dict(top_k=13),
                dict(topic_id=topics[0]),
            ):
                try:
                    with conn.begin_nested():
                        conn.scalar(RETRIEVE, params | invalid)
                except sa.exc.DataError as exc:
                    require(exc.orig.sqlstate == "22023", "invalid_search_code")
                else:
                    raise VerificationError("invalid_search_accepted")

            # Only synthetic records. Each independent corruption rolls back immediately.
            for change in (
                sa.update(IndexPlan).where(IndexPlan.job_id == job).values(generation=uuid4()),
                sa.update(IndexPlan).where(IndexPlan.job_id == job).values(signature="stale"),
                sa.update(IngestionJob).where(IngestionJob.id == job).values(state="queued"),
                sa.update(DocumentChunk).where(DocumentChunk.id == chunk).values(body="changed"),
            ):
                check = conn.begin_nested()
                try:
                    conn.exec_driver_sql("RESET ROLE")
                    conn.execute(change)
                    conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
                    require(not search(**target), "stale_search")
                finally:
                    check.rollback()
            require(search(**target) == exact, "retrieval_restored")
            _, note_release = index(notes, [pages[0]])
            require(not search(source_kind="notes"), "private_note")
            bind(admin)
            decision(notes, "publish", note_release)
            require(len(search(source_kind="notes", **target)) == 1, "published_note")
            require(
                len(search(unit_id=str(units[0]), topic_id=str(topics[0]))) == 1,
                "duplicate_passage",
            )
            bind(admin)
            decision(notes, "withdraw", REASON)
            require(not search(source_kind="notes"), "withdrawn_note")
            if answers:
                before = client.post(ROUTE, json={**selection, **target}).json()
                evidence = Passage.model_validate(before["items"][0])
                for person, item, expected in (
                    (reviewer, evidence, 503),
                    (student, evidence.model_copy(update={"title": "Altered title"}), 409),
                    (student, evidence.model_copy(update={"body": "Changed content."}), 409),
                ):
                    try:
                        finish(
                            engine,
                            person,
                            Question(**selection, **target),
                            UUID(before["request_id"]),
                            Outcome("insufficient_evidence", (item,)),
                            1,
                        )
                    except HTTPException as exc:
                        require(exc.status_code == expected, "answer_reference_check")
                    else:
                        raise VerificationError("invalid_answer_reference_accepted")
                print("Other user's search and altered title/body rejected.", flush=True)
            bind(admin)
            decision(source, "withdraw", REASON)
            if answers:
                try:
                    finish(
                        engine,
                        student,
                        Question(**selection, **target),
                        UUID(before["request_id"]),
                        Outcome("insufficient_evidence", (evidence,)),
                        1,
                    )
                except HTTPException as exc:
                    require(exc.status_code == 409, "answer_source_changed")
                else:
                    raise VerificationError("withdrawn_evidence_accepted")
            search(404)
        conn.exec_driver_sql("RESET ROLE")
        if answers:
            check_usage(conn, answer_ids)
            require(
                conn.scalar(
                    sa.select(UsageLog.id).where(
                        UsageLog.user_id == student.user_id,
                        UsageLog.route == "answer",
                        UsageLog.status == "source_changed",
                    )
                ),
                "withdrawal_usage",
            )
        logs = conn.scalars(
            sa.select(UsageLog.request_id).where(
                UsageLog.user_id == evaluator.user_id,
                UsageLog.route == "retrieval",
                UsageLog.tokens_in > 0,
                UsageLog.estimated_usd == 0,
                UsageLog.status.in_(["matched", "insufficient_evidence"]),
            )
        ).all()
        require(len(logs) == len(dataset()["test"]), "retrieval_usage")
        print("Search filters, citations, publication, stale data and usage passed.", flush=True)
    finally:
        outer.rollback()
    require(
        not conn.scalar(sa.select(UsageLog.id).where(UsageLog.request_id.in_([*logs, *answer_ids])))
        and not conn.scalar(
            sa.select(DocumentVersion.id).where(DocumentVersion.id.in_([source, notes]))
        ),
        "retrieval_cleanup",
    )
    print("Retrieval fixture rollback confirmed.", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--answers", action="store_true")
    parser.add_argument("--routing", action="store_true")
    parser.add_argument("--chat", action="store_true")
    parser.add_argument("--vision", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    if settings.app_env != "development":
        return 2
    engine = build_engine(settings)
    if engine is None:
        return 2

    @sa.event.listens_for(engine, "handle_error")
    def report_database_error(context):
        err = context.original_exception
        state = getattr(err, "sqlstate", None)
        if state not in {"22023", "P0001", "P0002"}:
            statement = context.statement or ""
            step = next(
                (
                    part
                    for part in (
                        "start_request",
                        "chat_quote_visible",
                        "write_chat",
                        "conversations",
                        "SAVEPOINT",
                    )
                    if part in statement
                ),
                "other",
            )
            print(
                "Database diagnostic",
                step,
                type(err).__name__,
                state,
                "disconnect",
                context.is_disconnect,
            )

    try:
        with engine.begin() as conn:
            verify_retrieval(
                conn, answers=args.answers, routing=args.routing, chat=args.chat, vision=args.vision
            )
    except VerificationError as exc:
        print("Retrieval check failed", exc)
        return 1
    except sa.exc.SQLAlchemyError as exc:
        original = getattr(exc, "orig", None)
        print(
            "Database check failed",
            type(exc).__name__,
            type(original).__name__,
            getattr(original, "sqlstate", None),
        )
        for step in traceback.extract_tb(exc.__traceback__):
            if "verify_" in step.filename:
                print("Verification step", step.name, step.lineno)
        return 1
    except Exception as exc:
        print("Retrieval check interrupted", type(exc).__name__)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
