"""Run the router against synthetic exams and the actual local models in a savepoint."""

from time import monotonic
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.auth.provider import Identity
from app.db.migrate import require
from app.db.verify_review import APPROVE, REASON, fixture
from app.models.activity import UsageLog
from app.models.exams import ExamPaper, QuestionFamily
from app.pyq.repository import WRITE as GROUP
from app.retrieval.evaluate import dataset
from app.review.repository import WRITE


def measure_routing(
    conn: sa.Connection,
    client: TestClient,
    selection: dict,
    source: UUID,
    units: list[UUID],
    admin: Identity,
    reviewer: Identity,
    student: Identity,
) -> None:
    test = conn.begin_nested()
    scope = UUID(selection["syllabus_version_id"])
    data = dataset()
    question = data["test"][0][1]
    try:
        conn.exec_driver_sql("RESET ROLE")
        docs = [fixture(conn, "exam", [question]) for _ in range(2)]
        revisions = dict.fromkeys(docs, 0)

        def bind(user):
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            require(
                conn.scalar(
                    sa.text("SELECT scholar.start_request(:u,:s)"),
                    dict(u=user.user_id, s=user.session_id),
                ),
                "routing_session",
            )

        def decide(doc, action, **fields):
            revisions[doc] = conn.scalar(
                WRITE, dict(doc=doc, operation=action, fields=fields, expected=revisions[doc])
            )

        def post(text, route, **params):
            start = monotonic()
            response = client.post("/v1/query", json={**selection, "question": text, **params})
            require(response.status_code == 200, f"routing_{route}_http_{response.status_code}")
            require(response.headers["cache-control"] == "no-store", "routing_cache")
            result = response.json()
            require(result["route"] == route, f"routing_{route}_got_{result['route']}")
            print(
                f"Routing {route} {result['status']} {round(1000 * (monotonic() - start))} ms",
                flush=True,
            )
            return result

        bind(admin)
        token = conn.scalar(
            sa.text("SELECT outline_token FROM scholar.admin_publication_preview WHERE id=:id"),
            dict(id=scope),
        )
        for i, doc in enumerate(docs):
            bind(reviewer)
            decide(doc, "page", page_number=1, checked=True)
            exam = dict(
                subject_id=selection["subject_id"],
                session_label="Synthetic",
                exam_year=2001 + i,
                exam_type="Regular",
                questions=[
                    dict(
                        number="1",
                        page_number=1,
                        approved_text=question,
                        unit_ids=[str(units[0])],
                        marks="7.50",
                    )
                ],
            )
            decide(doc, "approve", **APPROVE, syllabus_version_id=str(scope), exam=exam)
            bind(admin)
            decide(
                doc,
                "publish",
                syllabus_version_id=str(scope),
                scope_verified=True,
                outline_token=token,
            )

        listed = post("Unit I ke 7.5 marks ke PYQ dikhao", "pyq", exam={"session": "Synthetic"})
        items = listed["records"]["items"]
        require(
            len(items) == 2
            and all(q["question_text"] == question for q in items)
            and listed["applied_filters"]["unit_id"] == str(units[0])
            and listed["explanation"] is None,
            "routing_filters",
        )
        bind(reviewer)
        family = conn.scalar(
            GROUP,
            dict(
                target=None,
                revision=None,
                scope=scope,
                label=str(uuid4()),
                members=[UUID(q["id"]) for q in items],
                confirmed=True,
            ),
        )
        repeated = post("यूनिट १ के बार बार पूछे गए प्रश्न", "pyq")
        require(repeated["records"]["items"][0]["session_count"] == 2, "routing_repeats")
        last = post("Show the last exam", "pyq")
        require(
            last["records"]["latest_verified_year"] == 2002
            and last["records"]["latest_actual_exam"] == "unknown",
            "routing_last",
        )
        phrase = post("PYQs on child record", "pyq")
        require(
            len(phrase["records"]["items"]) == 2
            and phrase["applied_filters"]["contains"] == "child record",
            "routing_wording",
        )
        require(not post("PYQs on %", "missing_information")["records"]["items"], "routing_literal")
        post("Solve 2003 PYQs", "missing_information")
        post("Isko samjhao", "clarification")
        post("Show Unit 2 PYQ", "clarification", unit_id=str(units[0]))
        post("Solve the PYQs", "clarification")
        post(None, "image", input_kind="image")
        conn.exec_driver_sql("RESET ROLE")
        count = (
            sa.select(sa.func.count())
            .select_from(UsageLog)
            .where(UsageLog.user_id == student.user_id, UsageLog.route.in_(["answer", "retrieval"]))
        )
        require(conn.scalar(count) == 0, "routing_unnecessary_inference")
        bind(student)

        def check(result, page):
            answer = result["explanation"]
            require(
                result["status"] == "answered" and answer["status"] == "answered",
                "routing_supported",
            )
            ref = answer["citations"][0]
            require(
                ref["page_number"] == page
                and ref["document_version_id"] == str(source)
                and data["pages"][page - 1][ref["start_char"] : ref["end_char"]]
                == answer["answer"],
                "routing_quote",
            )

        check(post(data["test"][8][1], "concept"), 6)
        mixed = post("Solve 2001 PYQ", "mixed")
        check(mixed, 2)
        require(
            mixed["explained_question_id"] == items[1]["id"]
            and mixed["records"]["items"][0]["document_version_id"] == str(docs[0]),
            "routing_mixed_link",
        )
        post(data["test"][-1][1], "missing_information")
        bind(admin)
        decide(docs[0], "withdraw", **REASON)
        post("Solve 2001 PYQ", "missing_information")
        post("Repeated questions", "missing_information")
        conn.exec_driver_sql("RESET ROLE")
        require(conn.scalar(count) == 6, "routing_usage")
        print("Router verified 3 RAG calls, 6 usage rows and withdrawal.", flush=True)
    finally:
        test.rollback()
    conn.exec_driver_sql("RESET ROLE")
    require(
        not conn.scalar(
            sa.select(ExamPaper.document_version_id).where(ExamPaper.document_version_id.in_(docs))
        )
        and not conn.scalar(sa.select(QuestionFamily.id).where(QuestionFamily.id == family))
        and conn.scalar(count) == 0,
        "routing_cleanup",
    )
    conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
    print("Routing fixture rollback confirmed.", flush=True)
