"""Admin-only bounded, explicit indexing of reviewed academic sections."""

from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.dialects.postgresql import JSONB

from app.admin.repository import Resource, find, listing
from app.admin.schemas import Command
from app.api.admin import Database
from app.api.auth import guarded
from app.catalog.schemas import Page, Pagination
from app.indexing.chunks import MAX_INPUT
from app.review.schemas import PageNumber, Revision

router = APIRouter(prefix="/v1/admin", tags=["Academic indexing"])


class Section(Command):
    page_number: PageNumber
    start_char: int = Field(ge=0, lt=200000, strict=True)
    end_char: int = Field(gt=0, le=200000, strict=True)
    unit_id: UUID
    topic_id: UUID | None = None

    @model_validator(mode="after")
    def valid_range(self) -> Self:
        if self.end_char <= self.start_char:
            raise ValueError("Empty selection")
        return self


class IndexRequest(Command):
    syllabus_version_id: UUID
    review_revision: Revision
    outline_token: str = Field(pattern=r"^[a-f0-9]{64}$")
    sections: list[Section] = Field(min_length=1, max_length=500)
    replace_generation: UUID | None = None

    @model_validator(mode="after")
    def ordered(self) -> Self:
        previous = (0, 0)
        total = 0
        for s in self.sections:
            if (s.page_number, s.start_char) < previous:
                raise ValueError("Selections must be ordered and disjoint")
            previous = (s.page_number, s.end_char)
            total += s.end_char - s.start_char
        if total > MAX_INPUT:
            raise ValueError("Selection too large")
        return self


class Job(BaseModel):
    id: UUID
    document_version_id: UUID
    syllabus_version_id: UUID
    state: str
    attempts: int
    error_code: str | None
    lease_until: datetime | None
    generation: UUID
    model_id: UUID
    provider: str
    model_name: str
    model_revision: str
    dimensions: int
    sections: list[Section]
    chunk_count: int
    created_at: datetime


class Filters(Pagination):
    document_version_id: UUID | None = None
    syllabus_version_id: UUID | None = None
    id: UUID | None = None


class Chunk(BaseModel):
    id: UUID
    job_id: UUID
    ordinal: int
    document_version_id: UUID
    syllabus_version_id: UUID
    unit_id: UUID
    topic_id: UUID | None
    section_number: int
    page_number: int
    start_char: int
    end_char: int
    tokens: int
    body: str


class ChunkFilter(Pagination):
    job_id: UUID


JOBS = Resource("index_jobs", Job, "created_at")
CHUNKS = Resource("index_chunks", Chunk, "ordinal")
REQUEST = sa.text(
    "SELECT scholar.request_index(:doc,:scope,:expected,:token,:parts,:generation)"
).bindparams(
    sa.bindparam("expected", type_=sa.BigInteger),
    sa.bindparam("parts", type_=JSONB),
    sa.bindparam("generation", type_=sa.Uuid),
)


@router.post("/documents/{version_id}/index-jobs", status_code=202, dependencies=guarded)
def enqueue(db: Database, version_id: UUID, body: IndexRequest) -> Job:
    params = dict(
        doc=version_id,
        scope=body.syllabus_version_id,
        expected=body.review_revision,
        token=body.outline_token,
        generation=body.replace_generation,
        parts=[s.model_dump(mode="json", exclude_none=True) for s in body.sections],
    )
    try:
        job = db.scalar(REQUEST, params)
    except sa.exc.DBAPIError as exc:
        code = getattr(exc.orig, "sqlstate", None)
        if code == "42501":
            raise HTTPException(403, "Admin required") from None
        if code in {"22023", "22003", "22P02", "23514"}:
            raise HTTPException(422, "Invalid sections") from None
        if code in {"P0001", "23505", "23503", "55P03", "40001", "40P01"}:
            raise HTTPException(409, "Check source, selections, outline and generation") from None
        raise
    saved = find(db, JOBS, job)
    if saved is None:
        raise HTTPException(503, "Index request unavailable")
    return saved


@router.get("/index-jobs")
def index_jobs(db: Database, query: Annotated[Filters, Query()]) -> Page[Job]:
    return listing(db, JOBS, query)


@router.get("/index-jobs/{job_id}/chunks")
def chunks(db: Database, job_id: UUID, query: Annotated[Pagination, Query()]) -> Page[Chunk]:
    return listing(db, CHUNKS, ChunkFilter(job_id=job_id, **query.model_dump()))
