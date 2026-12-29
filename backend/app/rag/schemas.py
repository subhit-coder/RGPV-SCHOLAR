"""Inputs reuse the catalog selection and normalization rules of student search."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.retrieval.schemas import Kind, Search


class Question(Search):
    top_k: int = Field(default=5, strict=True, ge=1, le=5)


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: int = Field(ge=0, le=5)
    answer: str = Field(max_length=1200)


class Citation(BaseModel):
    chunk_id: UUID
    document_version_id: UUID
    document_revision: int
    syllabus_version_id: UUID
    title: str
    kind: Kind
    unit_id: UUID
    unit_number: int
    topic_id: UUID | None
    page_number: int
    start_char: int
    end_char: int


class Answer(BaseModel):
    request_id: UUID
    retrieval_id: UUID
    status: Literal["answered", "insufficient_evidence"]
    answer: str | None
    citations: list[Citation]
