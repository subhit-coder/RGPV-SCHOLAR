"""Read private extraction progress and pages or explicitly retry a failed draft."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.admin.repository import Resource, listing
from app.api.admin import Database
from app.api.auth import guarded
from app.catalog.schemas import Page, Pagination

router = APIRouter(prefix="/v1/admin", tags=["Document processing"])
State = Literal["queued", "running", "failed", "review_required", "indexing", "completed"]


class Job(BaseModel):
    id: UUID
    document_version_id: UUID
    page_count: int
    state: State
    attempts: int
    error_code: str | None
    lease_until: datetime | None
    created_at: datetime


class JobFilter(Pagination):
    document_version_id: UUID | None = None
    state: State | None = None


class ExtractedPage(BaseModel):
    document_version_id: UUID
    page_number: int
    raw_text: str
    cleaned_text: str | None
    used_ocr: bool


class PageFilter(Pagination):
    limit: int = Field(5, ge=1, le=10)
    page_number: int | None = Field(None, ge=1, le=500)


class RetryResult(BaseModel):
    id: UUID
    state: Literal["queued"] = "queued"


JOBS = Resource("extraction_jobs", Job, "created_at")
PAGES = Resource("extracted_pages", ExtractedPage, "page_number")


@router.get("/ingestion-jobs")
def jobs(db: Database, query: Annotated[JobFilter, Query()]) -> Page[Job]:
    return listing(db, JOBS, query)


@router.get("/documents/{version_id}/pages")
def pages(
    db: Database, version_id: UUID, query: Annotated[PageFilter, Query()]
) -> Page[ExtractedPage]:
    view = PAGES.view
    stmt = sa.select(view).where(view.c.document_version_id == version_id)
    if query.page_number is not None:
        stmt = stmt.where(view.c.page_number == query.page_number)
    rows = (
        db.execute(stmt.order_by(view.c.page_number).offset(query.offset).limit(query.limit + 1))
        .mappings()
        .all()
    )
    return Page(
        items=[ExtractedPage.model_validate(row) for row in rows[: query.limit]],
        offset=query.offset,
        limit=query.limit,
        has_more=len(rows) > query.limit,
    )


@router.post("/ingestion-jobs/{job_id}/retry", status_code=202, dependencies=guarded)
def retry(db: Database, job_id: UUID) -> RetryResult:
    if not db.scalar(sa.text("SELECT scholar.retry_extraction(:job)"), {"job": job_id}):
        raise HTTPException(409, "Job unavailable for retry")
    return RetryResult(id=job_id)
