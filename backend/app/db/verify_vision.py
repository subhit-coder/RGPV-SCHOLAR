"""Verify synthetic image bytes through local OCR, scoped retrieval and cited generation."""

from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.db.migrate import require
from app.models.activity import Conversation, UsageLog
from app.retrieval.evaluate import dataset
from app.vision.evaluate import diagram, printed

HEADERS = {"X-Scholar-Client": "web"}
UPLOAD = "/v1/uploads/images"
SOLVE = "/v1/vision/solve"


def measure_vision(
    conn: sa.Connection,
    client: TestClient,
    selection: dict,
    source: UUID,
    student,
    other,
    switch,
    withdraw,
) -> None:
    savepoint = conn.begin_nested()
    users = [student.user_id, other.user_id]
    logs = (
        sa.select(sa.func.count())
        .select_from(UsageLog)
        .where(UsageLog.user_id.in_(users), UsageLog.route.in_(["retrieval", "answer"]))
    )
    try:

        def upload(raw, fmt="png"):
            res = client.post(
                UPLOAD, headers=HEADERS, files={"image": (f"test.{fmt}", raw, f"image/{fmt}")}
            )
            require(res.status_code == 201, f"vision_upload_{res.status_code}")
            require(res.headers.get("cache-control") == "no-store", "vision_upload_cache")
            return res.json()

        def solve(data, expected=200):
            res = client.post(SOLVE, headers=HEADERS, json=data)
            require(res.status_code == expected, f"vision_solve_{expected}_got_{res.status_code}")
            require(res.headers.get("cache-control") == "no-store", "vision_cache")
            return res.json()

        question = dataset()["test"][0][1]
        preview = upload(printed(question))
        require(preview["candidates"] == [question], "vision_recognized")
        body = selection | dict(
            question=question, confirmed=True, upload_token=preview["upload_token"]
        )
        solve(body | dict(confirmed=False), 422)
        solve(body | dict(subject_id=str(uuid4())), 404)
        switch(other)
        solve(body, 404)
        switch(student)
        print(
            "Printed question recognized. Wrong user, scope and unconfirmed text blocked.",
            flush=True,
        )
        result = solve(body)
        require(result["status"] == "answered" and result["method"] == "academic", "vision_answer")
        answer = result["result"]["explanation"]
        ref = answer["citations"][0]
        quote = dataset()["pages"][1][ref["start_char"] : ref["end_char"]]
        require(
            ref["document_version_id"] == str(source)
            and ref["page_number"] == 2
            and quote == answer["answer"] == " ".join(result["steps"]),
            "vision_cited_quote",
        )
        print("Confirmed image question matched the reviewed quotation on page 2.", flush=True)
        equation = upload(printed("2x + 3 = 11", "JPEG"), "jpeg")
        computed = solve(
            body | dict(question=equation["candidates"][0], upload_token=equation["upload_token"])
        )
        require(computed["conclusion"] == "x = 4" and len(computed["steps"]) == 4, "vision_math")
        chart = upload(diagram())
        require(chart["kind"] == "flow", "vision_diagram")
        path = solve(
            body | dict(question=chart["candidates"][0], upload_token=chart["upload_token"])
        )
        require(path["method"] == "flow" and "END" in path["conclusion"], "vision_flow")
        multi = upload(
            printed("1. Explain normalization.\n2. Show verified 2001 PYQs.", "WEBP"), "webp"
        )
        require(multi["status"] == "choose_question", "vision_multi")
        choice = body | dict(question="Show verified 2001 PYQs", upload_token=multi["upload_token"])
        solve(choice, 422)
        missing = solve(choice | dict(question_number=2))
        require(
            missing["status"] == "insufficient_evidence" and not missing["steps"], "vision_missing"
        )
        print("Equation, flowchart, choice and absent PYQ checks passed.", flush=True)
        withdraw()
        solve(body, 404)
        conn.exec_driver_sql("RESET ROLE")
        require(
            conn.scalar(logs) == 2
            and not conn.scalar(sa.select(Conversation.id).where(Conversation.user_id.in_(users))),
            "vision_usage",
        )
    finally:
        savepoint.rollback()
    conn.exec_driver_sql("RESET ROLE")
    require(conn.scalar(logs) == 0, "vision_cleanup")
    print("Withdrawal, usage and rollback confirmed. No chat created.", flush=True)
