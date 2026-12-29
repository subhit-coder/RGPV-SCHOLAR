"""Development-only answer evaluation inside the retrieval fixture's savepoint."""

import json
from statistics import median
from time import monotonic
from uuid import UUID

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.db.migrate import require
from app.models.activity import UsageLog
from app.rag import assets
from app.retrieval.evaluate import FIXTURE, dataset


def measure_answers(client: TestClient, selection: dict, source: UUID, select_user) -> list[UUID]:
    data = dataset()
    labels = json.loads(FIXTURE.with_name("answers.json").read_text(encoding="utf-8"))
    cases = [*data["test"], *labels["missing_details"]]
    request_ids = []
    elapsed = []
    for i, (language, question, relevant) in enumerate(cases):
        select_user(i // 5)
        start = monotonic()
        response = client.post("/v1/answers", json={**selection, "question": question})
        elapsed.append(round(1000 * (monotonic() - start)))
        require(response.status_code == 200, f"answer_{i + 1}_http_{response.status_code}")
        result = response.json()
        require(response.headers["cache-control"] == "no-store", "answer_cache")
        request_ids.append(UUID(result["request_id"]))
        if result["status"] == "answered":
            require(len(result["citations"]) == 1 and result["answer"], "answer_shape")
            ref = result["citations"][0]
            page = ref["page_number"]
            actual = data["pages"][page - 1][ref["start_char"] : ref["end_char"]]
            require(
                ref["document_version_id"] == str(source)
                and ref["syllabus_version_id"] == selection["syllabus_version_id"]
                and actual == result["answer"],
                "answer_citation",
            )
            if relevant:
                correct = page in relevant and any(
                    concept in actual.casefold() for concept in labels["concepts"][i]
                )
                label = "supported" if correct else "wrong_concept"
            else:
                label = "false_answer"
        else:
            require(result["answer"] is None and result["citations"] == [], "answer_leak")
            label = "missed" if relevant else "abstained"
        print(f"Answer {i + 1} {language} {label} {elapsed[-1]} ms", flush=True)
    print(
        f"Answer latency n={len(elapsed)}, median={median(elapsed)} ms, max={max(elapsed)} ms",
        flush=True,
    )
    return request_ids


def check_usage(conn: sa.Connection, ids: list[UUID]) -> None:
    rows = conn.execute(
        sa.select(
            UsageLog.status,
            sa.func.count(),
            sa.func.sum(UsageLog.tokens_in),
            sa.func.sum(UsageLog.tokens_out),
        )
        .where(
            UsageLog.request_id.in_(ids),
            UsageLog.route == "answer",
            UsageLog.provider_model == assets.MODEL,
            UsageLog.estimated_usd == 0,
        )
        .group_by(UsageLog.status)
    ).all()
    require(sum(r[1] for r in rows) == len(ids), "answer_usage")
    require(any(r[0] == "answered" and r[2] > 0 and r[3] > 0 for r in rows), "answer_generation")
    print("Answer usage by status, count, prompt and output tokens", rows, flush=True)
