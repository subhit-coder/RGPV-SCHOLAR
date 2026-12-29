"""Revalidate visibility around local inference without holding a pool connection."""

from time import monotonic
from uuid import uuid4

import sqlalchemy as sa
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import JSONB

from app.auth.provider import Identity
from app.auth.repository import request_connection
from app.indexing.assets import REVISION
from app.retrieval.queries import QueryEncoder
from app.retrieval.schemas import Results, Search

OPTIONAL_IDS = (sa.bindparam("unit_id", type_=sa.Uuid), sa.bindparam("topic_id", type_=sa.Uuid))
VISIBLE = sa.text("""
    SELECT EXISTS (
        SELECT 1 FROM scholar.catalog_outline
        WHERE id=:syllabus_version_id AND branch_id=:branch_id
          AND semester=:semester AND subject_id=:subject_id
          AND (CAST(:unit_id AS uuid) IS NULL OR unit_id=:unit_id)
          AND (CAST(:topic_id AS uuid) IS NULL OR topic_id=:topic_id)
    )
""").bindparams(*OPTIONAL_IDS)
RETRIEVE = sa.text("""
    SELECT scholar.retrieve_chunks(:branch_id,:semester,:subject_id,:syllabus_version_id,
        :unit_id,:topic_id,:source_kind,:top_k,:embedding,:revision,:request_id,:tokens,:elapsed)
""").bindparams(
    *OPTIONAL_IDS,
    sa.bindparam("source_kind", type_=sa.Text),
    sa.bindparam("embedding", type_=JSONB),
)


def search(
    engine: sa.Engine | None, user: Identity, encoder: QueryEncoder, body: Search
) -> Results:
    start = monotonic()
    params = body.model_dump(exclude={"question"})
    with request_connection(engine, user) as conn:
        if not conn.scalar(VISIBLE, params):
            raise HTTPException(404, "Selection unavailable")
    vector, count = encoder.encode(body.question)
    request_id = uuid4()
    with request_connection(engine, user) as conn:
        conn.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        rows = conn.scalar(
            RETRIEVE,
            dict(
                **params,
                embedding=vector,
                revision=REVISION,
                request_id=request_id,
                tokens=count,
                elapsed=int((monotonic() - start) * 1000),
            ),
        )
        if rows is None:
            raise HTTPException(404, "Selection unavailable")
        return Results(
            request_id=request_id,
            status="matched" if rows else "insufficient_evidence",
            items=rows,
        )
