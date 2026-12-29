"""Retrieve published passages, generate off-connection and verify every source again."""

from hashlib import sha256
from time import monotonic
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import JSONB

from app.auth.provider import Identity
from app.auth.repository import request_connection
from app.rag import assets
from app.rag.chain import Outcome
from app.rag.provider import Answerer
from app.rag.schemas import Answer, Question
from app.retrieval.queries import QueryEncoder
from app.retrieval.schemas import Passage
from app.retrieval.service import search

FINISH = sa.text("""
    SELECT scholar.finish_answer(:answer_id,:search_id,:branch_id,:semester,:subject_id,
        :syllabus_version_id,:unit_id,:topic_id,:source_kind,:refs,:model,:outcome,
        :input_count,:output_count,:elapsed)
""").bindparams(
    sa.bindparam("unit_id", type_=sa.Uuid),
    sa.bindparam("topic_id", type_=sa.Uuid),
    sa.bindparam("source_kind", type_=sa.Text),
    sa.bindparam("refs", type_=JSONB),
)


def reference(p: Passage) -> dict:
    return {
        **p.model_dump(mode="json", exclude={"score", "body", "title", "syllabus_version_id"}),
        "body_hash": sha256(p.body.encode()).hexdigest(),
        "title_hash": sha256(p.title.encode()).hexdigest(),
    }


def finish(
    engine: sa.Engine,
    user: Identity,
    body: Question,
    search_id: UUID,
    result: Outcome,
    elapsed: int,
) -> Answer:
    answer_id = uuid4()
    params = dict(
        **body.model_dump(exclude={"question", "top_k"}),
        answer_id=answer_id,
        search_id=search_id,
        refs=[reference(p) for p in result.context],
        model=assets.MODEL,
        outcome=result.status,
        input_count=result.tokens_in,
        output_count=result.tokens_out,
        elapsed=elapsed,
    )
    with request_connection(engine, user) as conn:
        conn.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        allowed = conn.scalar(FINISH, params)
    if not allowed:
        raise HTTPException(409, "Academic sources changed. Search again.")
    if result.status in {"unavailable", "timeout"}:
        raise HTTPException(503, "Answer generator unavailable")
    if result.status == "input_limit":
        raise HTTPException(422, "Question and evidence exceed the model context limit")
    answered = result.status == "answered" and result.citation is not None and bool(result.text)
    return Answer(
        request_id=answer_id,
        retrieval_id=search_id,
        status="answered" if answered else "insufficient_evidence",
        answer=result.text if answered else None,
        citations=[result.citation] if answered else [],
    )


def ask(
    engine: sa.Engine | None,
    user: Identity,
    encoder: QueryEncoder,
    generator: Answerer,
    body: Question,
) -> Answer:
    start = monotonic()
    evidence = search(engine, user, encoder, body)
    result = generator.answer(body.question, evidence.items)
    elapsed = int((monotonic() - start) * 1000)
    return finish(engine, user, body, evidence.request_id, result, elapsed)
