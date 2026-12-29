"""Review staff may prepare academic material. Only administrators control release."""

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response

from app.api.admin import Database
from app.api.auth import User, guarded
from app.api.documents import pdf_attachment, storage_client
from app.api.extraction import PageFilter
from app.auth.repository import request_connection
from app.catalog.schemas import Page, Pagination
from app.review import repository as repo
from app.review import schemas as m
from app.storage.client import PDF, StorageError

router = APIRouter(
    prefix="/v1",
    tags=["Academic review and publication"],
    responses={
        401: {"description": "Active session required"},
        403: {"description": "Staff permission required"},
        404: {"description": "Review item unavailable"},
        409: {"description": "Stale revision or unmet publication checks"},
        503: {"description": "Service unavailable"},
    },
)
BASE = "/review/documents"
ITEM = BASE + "/{version_id}"


def staff_connection(request: Request, user: User) -> Iterator[sa.Connection]:
    with request_connection(request.app.state.db_engine, user) as conn:
        conn.exec_driver_sql("SET LOCAL lock_timeout = '3s'")
        conn.exec_driver_sql("SET LOCAL statement_timeout = '12s'")
        if not conn.scalar(sa.text("SELECT scholar.can_review()")):
            raise HTTPException(403, "Reviewer or admin access required")
        yield conn


Staff = Annotated[sa.Connection, Depends(staff_connection, scope="function")]


@router.get(BASE)
def pending_reviews(
    db: Staff, query: Annotated[m.DocumentFilter, Query()]
) -> Page[m.ReviewDocument]:
    return repo.listing(db, m.ReviewDocument, query)


@router.get(ITEM + "/pages")
def review_pages(
    db: Staff, version_id: UUID, query: Annotated[PageFilter, Query()]
) -> Page[m.ReviewPage]:
    return repo.listing(db, m.ReviewPage, query, version_id)


@router.get(ITEM + "/history")
def decisions(db: Staff, version_id: UUID, query: Annotated[Pagination, Query()]) -> Page[m.Event]:
    return repo.listing(db, m.Event, query, version_id)


@router.get(ITEM + "/questions")
def questions(
    db: Staff, version_id: UUID, query: Annotated[Pagination, Query()]
) -> Page[m.VerifiedQuestion]:
    return repo.listing(db, m.VerifiedQuestion, query, version_id)


@router.get(
    ITEM + "/source",
    response_class=Response,
    responses={200: {"content": {PDF: {"schema": {"type": "string", "format": "binary"}}}}},
)
def review_source(request: Request, user: User, version_id: UUID) -> Response:
    # Authorize against the restricted view, then release the connection before network I/O.
    with request_connection(request.app.state.db_engine, user) as conn:
        if not conn.scalar(sa.text("SELECT scholar.can_review()")):
            raise HTTPException(403, "Reviewer or admin access required")
        row = conn.execute(
            sa.text(
                "SELECT ticket_id, sha256, byte_size FROM scholar.review_documents WHERE id=:id"
            ),
            {"id": version_id},
        ).one_or_none()
        if row is None:
            raise HTTPException(404, "Source unavailable")
    storage = storage_client(request)
    try:
        storage.ensure_bucket()
        data = storage.download(row.ticket_id, row.sha256, row.byte_size)
    except StorageError:
        raise HTTPException(503, "Source unavailable") from None
    return pdf_attachment(version_id, data)


@router.post(ITEM + "/pages/{page_number}", dependencies=guarded)
def check_page(
    db: Staff,
    version_id: UUID,
    page_number: Annotated[int, Path(ge=1, le=500)],
    body: m.PageDecision,
) -> m.ReviewDocument:
    return repo.decide(db, version_id, "page", body, page_number)


@router.post(ITEM + "/approve", dependencies=guarded)
def approve(db: Staff, version_id: UUID, body: m.Approval) -> m.ReviewDocument:
    return repo.decide(db, version_id, "approve", body)


@router.post(ITEM + "/reject", dependencies=guarded)
def reject(db: Staff, version_id: UUID, body: m.Reason) -> m.ReviewDocument:
    return repo.decide(db, version_id, "reject", body)


@router.post(ITEM + "/reopen", dependencies=guarded)
def reopen(db: Staff, version_id: UUID, body: m.Reason) -> m.ReviewDocument:
    return repo.decide(db, version_id, "reopen", body)


@router.get("/admin/versions/{item_id}/publication")
def publication_preview(db: Database, item_id: UUID) -> m.Preview:
    return repo.one(db, m.Preview, item_id)


@router.post("/admin/documents/{version_id}/publish", dependencies=guarded)
def publish(db: Database, version_id: UUID, body: m.Publication) -> m.ReviewDocument:
    return repo.decide(db, version_id, "publish", body)


@router.post("/admin/documents/{version_id}/withdraw", dependencies=guarded)
def withdraw(db: Database, version_id: UUID, body: m.Reason) -> m.ReviewDocument:
    return repo.decide(db, version_id, "withdraw", body)
