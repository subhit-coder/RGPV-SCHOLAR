"""Fixed private views. Each decision and its audit readback share a transaction."""

from typing import Literal
from uuid import UUID

import sqlalchemy as sa
from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy.dialects.postgresql import JSONB

from app.catalog.schemas import Page, Pagination
from app.db.base import SCHEMA
from app.review import schemas as m

type Operation = Literal["page", "approve", "reject", "reopen", "publish", "withdraw"]

WRITE = sa.text("SELECT scholar.review_document(:doc,:expected,:operation,:fields)").bindparams(
    sa.bindparam("expected", type_=sa.BigInteger), sa.bindparam("fields", type_=JSONB)
)
VIEWS = {
    m.ReviewDocument: "review_documents",
    m.ReviewPage: "review_pages",
    m.Event: "review_history",
    m.VerifiedQuestion: "review_questions",
    m.Preview: "admin_publication_preview",
}


def view(model: type[BaseModel]):
    return sa.table(VIEWS[model], *(sa.column(k) for k in model.model_fields), schema=SCHEMA)


def one[T: BaseModel](conn: sa.Connection, model: type[T], item: UUID) -> T:
    table = view(model)
    row = conn.execute(sa.select(table).where(table.c.id == item)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Review item unavailable")
    return model.model_validate(row)


def listing[T: BaseModel](
    conn: sa.Connection, model: type[T], params: Pagination, version_id: UUID | None = None
) -> Page[T]:
    table = view(model)
    query = sa.select(table)
    if version_id is not None:
        query = query.where(table.c.document_version_id == version_id)
    for key, value in params.model_dump(exclude={"limit", "offset"}, exclude_none=True).items():
        query = query.where(table.c[key] == value)
    if model is m.ReviewDocument:
        query = query.order_by(table.c.created_at, table.c.id)
    elif model is m.ReviewPage:
        query = query.order_by(table.c.page_number)
    elif model is m.VerifiedQuestion:
        query = query.order_by(table.c.page_number, table.c.number, table.c.id)
    else:
        query = query.order_by(table.c.id.desc())
    rows = conn.execute(query.limit(params.limit + 1).offset(params.offset)).mappings().all()
    return Page(
        items=[model.model_validate(row) for row in rows[: params.limit]],
        offset=params.offset,
        limit=params.limit,
        has_more=len(rows) > params.limit,
    )


def decide(
    conn: sa.Connection,
    version_id: UUID,
    operation: Operation,
    body: m.CheckedCommand,
    page_number: int | None = None,
) -> m.ReviewDocument:
    fields = body.model_dump(mode="json", exclude_none=True, exclude={"review_revision"})
    if page_number is not None:
        fields["page_number"] = page_number
    try:
        revision = conn.scalar(
            WRITE,
            {
                "doc": version_id,
                "expected": body.review_revision,
                "operation": operation,
                "fields": fields,
            },
        )
    except sa.exc.DBAPIError as exc:
        state = getattr(exc.orig, "sqlstate", None)
        if state == "42501":
            raise HTTPException(403, "Staff permission required") from None
        if state in {"P0001", "23503", "23505", "55P03", "40001", "40P01"}:
            raise HTTPException(
                409, "Refresh the review and check eligibility, pages and scope"
            ) from None
        if state in {"23502", "23514", "22023", "22P02", "22003", "22001", "22007", "22008"}:
            raise HTTPException(422, "Invalid review fields") from None
        raise
    result = one(conn, m.ReviewDocument, version_id)
    if result.review_revision != revision:
        raise HTTPException(503, "Review could not be verified")
    return result
