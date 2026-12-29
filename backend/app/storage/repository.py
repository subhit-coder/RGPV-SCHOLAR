"""Session-bound upload commands and admin-only inventory. No Storage network I/O here."""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy.dialects.postgresql import JSONB

from app.admin.repository import Resource, listing
from app.auth.provider import Identity
from app.auth.repository import request_connection
from app.catalog.schemas import Page, Pagination


class Ticket(BaseModel):
    id: UUID
    byte_size: int
    page_count: int
    created_at: datetime
    completed_at: datetime | None
    document_version_id: UUID | None


class DocumentInfo(BaseModel):
    id: UUID
    document_id: UUID
    title: str
    kind: str
    revision: int
    review_status: str
    publication_status: str
    created_at: datetime
    byte_size: int
    page_count: int


class Filter(Pagination):
    document_id: UUID | None = None


documents = Resource("documents", DocumentInfo, "created_at")
uploads = Resource("uploads", Ticket, "created_at")
RESERVE = sa.text(
    "SELECT scholar.reserve_pdf(:digest, CAST(:size AS integer), CAST(:pages AS integer), :meta)"
).bindparams(sa.bindparam("meta", type_=JSONB))
COMPLETE = sa.text("SELECT scholar.complete_pdf(:ticket, :meta)").bindparams(
    sa.bindparam("meta", type_=JSONB)
)


def command(engine: sa.Engine, user: Identity, statement: sa.TextClause, **values) -> UUID:
    with request_connection(engine, user) as conn:
        conn.exec_driver_sql("SET LOCAL lock_timeout = '3s'")
        conn.exec_driver_sql("SET LOCAL statement_timeout = '8s'")
        try:
            return conn.scalar(statement, values)
        except sa.exc.DBAPIError as exc:
            state = getattr(exc.orig, "sqlstate", None)
            if state == "42501":
                raise HTTPException(403, "Document intake not allowed") from None
            if state == "23505":
                raise HTTPException(409, "Duplicate PDF or conflicting pending upload") from None
            if state in {"P0001", "23503", "55P03"}:
                raise HTTPException(409, "Check the document and upload state") from None
            if state in {"23514", "22023"}:
                raise HTTPException(422, "Invalid document fields") from None
            raise


def list_documents(conn: sa.Connection, query: Filter) -> Page[DocumentInfo]:
    return listing(conn, documents, query)


def list_uploads(conn: sa.Connection, query: Pagination) -> Page[Ticket]:
    return listing(conn, uploads, query)


def get(engine: sa.Engine, user: Identity, version: UUID) -> sa.RowMapping:
    with request_connection(engine, user) as conn:
        row = (
            conn.execute(
                sa.text("SELECT * FROM scholar.admin_documents WHERE id=:vid"), {"vid": version}
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise HTTPException(404, "Document version unavailable")
        return row


def receipt(engine: sa.Engine, user: Identity, version: UUID) -> DocumentInfo:
    """Return metadata only; this does not grant private file or inventory access."""
    with request_connection(engine, user) as conn:
        row = (
            conn.execute(
                sa.text("SELECT * FROM scholar.upload_receipts WHERE id=:vid"), {"vid": version}
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise HTTPException(404, "Upload receipt unavailable")
        return DocumentInfo.model_validate(row)
