"""Explicit commands for reviewer decisions and publication of a checked scope."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool, field_validator, model_validator

from app.admin.schemas import Command
from app.catalog.schemas import Pagination

type Revision = Annotated[int, Field(ge=0, le=9223372036854775807, strict=True)]
type Confirmation = Annotated[StrictBool, Field(description="Must be explicitly true")]
type ShortText = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f\x7f]+$")]
type PageNumber = Annotated[int, Field(ge=1, le=500, strict=True)]
type Status = Literal["draft", "approved", "rejected"]


class CheckedCommand(Command):
    review_revision: Revision

    @field_validator(
        "checked", "content_verified", "rights_verified", "scope_verified", check_fields=False
    )
    @classmethod
    def confirm(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Explicit confirmation required")
        return value


class PageDecision(CheckedCommand):
    checked: Confirmation
    corrected_text: str | None = Field(default=None, max_length=200000)

    @field_validator("corrected_text")
    @classmethod
    def require_text(cls, value: str | None) -> str | None:
        if value is not None and (not value or "\0" in value):
            raise ValueError("Use a valid correction or omit it to confirm extracted text")
        return value


class Reason(CheckedCommand):
    note: str = Field(min_length=8, max_length=1000, pattern=r"^[^\x00-\x1f\x7f]+$")


class Question(Command):
    number: ShortText
    page_number: PageNumber
    raw_excerpt: str | None = Field(default=None, min_length=1, max_length=10000)
    approved_text: str = Field(min_length=1, max_length=10000)
    marks: Decimal | None = Field(
        default=None, ge=0, max_digits=6, decimal_places=2, allow_inf_nan=False
    )
    unit_ids: list[UUID] = Field(min_length=1, max_length=50)
    rationale: str | None = Field(default=None, min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_question(self) -> Self:
        if len(self.unit_ids) != len(set(self.unit_ids)):
            raise ValueError("Duplicate unit")
        if any("\x00" in (s or "") for s in (self.raw_excerpt, self.approved_text, self.rationale)):
            raise ValueError("Invalid question")
        return self


class Exam(Command):
    subject_id: UUID
    exam_type: ShortText
    session_label: ShortText
    session_date: date | None = None
    exam_year: int | None = Field(default=None, ge=1000, le=9999, strict=True)
    paper_code: ShortText | None = None
    questions: list[Question] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_numbers(self) -> Self:
        if self.session_date and self.exam_year and self.session_date.year != self.exam_year:
            raise ValueError("Verified date and year disagree")
        if len({q.number for q in self.questions}) != len(self.questions):
            raise ValueError("Duplicate question number")
        return self


class Approval(CheckedCommand):
    content_verified: Confirmation
    rights_verified: Confirmation
    evidence_reference: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{5,159}$")
    syllabus_version_id: UUID | None = None
    exam: Exam | None = None

    @model_validator(mode="after")
    def require_scope(self) -> Self:
        if self.exam and self.syllabus_version_id is None:
            raise ValueError("Exam requires syllabus scope")
        return self


class Publication(CheckedCommand):
    syllabus_version_id: UUID
    outline_token: str = Field(pattern=r"^[a-f0-9]{64}$")
    scope_verified: Confirmation


class DocumentFilter(Pagination):
    id: UUID | None = None
    review_status: Status | None = None
    kind: Literal["syllabus", "notes", "exam"] | None = None


class ReviewDocument(BaseModel):
    id: UUID
    title: str
    kind: str
    revision: int
    source_url: str | None
    rights: str
    review_status: Status
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    publication_status: str
    published_at: datetime | None
    created_at: datetime
    page_count: int
    pages_checked: int
    review_revision: int


class ReviewPage(BaseModel):
    document_version_id: UUID
    page_number: int
    raw_text: str
    cleaned_text: str | None
    corrected_text: str | None
    effective_text: str
    used_ocr: bool
    checked_by: UUID | None
    checked_at: datetime | None
    review_revision: int


class Event(BaseModel):
    id: int
    actor_id: UUID | None
    action: str
    document_version_id: UUID
    page_number: int | None
    corrected: bool
    note: str | None
    evidence_reference: str | None
    syllabus_version_id: UUID | None
    created_at: datetime


class VerifiedQuestion(BaseModel):
    id: UUID
    document_version_id: UUID
    subject_id: UUID
    session_label: str
    session_date: date | None
    exam_year: int | None = None
    exam_type: str
    paper_code: str | None
    number: str
    page_number: int
    raw_text: str
    approved_text: str
    marks: Decimal | None
    unit_ids: list[UUID]


class Topic(BaseModel):
    id: UUID
    title: str
    position: int


class Unit(BaseModel):
    id: UUID
    title: str
    number: int
    topics: list[Topic]


class Preview(BaseModel):
    id: UUID
    document_version_id: UUID | None
    status: str
    scheme: str
    effective_from: date | None
    branch_code: str
    semester: int
    subject_code: str
    subject_name: str
    outline: list[Unit]
    complete: bool
    outline_token: str
