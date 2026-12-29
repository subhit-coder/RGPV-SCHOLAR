"""Only approved transcriptions and public catalog identifiers leave this API."""

from datetime import date
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from app.admin.schemas import Command
from app.catalog.schemas import Page, Pagination
from app.review.schemas import Revision, ShortText


class ExamTerms(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: int | None = Field(default=None, ge=1000, le=9999)
    session: ShortText | None = None
    exam_type: ShortText | None = None
    marks: Decimal | None = Field(
        default=None, ge=0, max_digits=6, decimal_places=2, allow_inf_nan=False
    )
    family_id: UUID | None = None
    document_version_id: UUID | None = None
    contains: ShortText | None = None

    @field_validator("session", "exam_type", "contains")
    @classmethod
    def nonblank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Blank label")
        return value.strip() if value is not None else None


class Filters(Pagination, ExamTerms):
    branch_id: UUID
    semester: int = Field(ge=1, le=8)
    subject_id: UUID
    syllabus_version_id: UUID
    unit_id: UUID | None = None
    limit: int = Field(default=20, ge=1, le=50)


class Question(BaseModel):
    id: UUID
    branch_id: UUID
    semester: int
    subject_id: UUID
    syllabus_version_id: UUID
    unit_ids: list[UUID]
    number: str
    question_text: str
    marks: Decimal | None
    exam_year: int | None
    session_label: str
    session_date: date | None
    exam_type: str
    paper_code: str | None
    title: str
    document_version_id: UUID
    document_revision: int
    page_number: int
    family_id: UUID | None
    family_label: str | None


class Questions(Page[Question]):
    coverage: Literal["verified_records_only"] = "verified_records_only"


class Latest(Page[Question]):
    status: Literal["latest_verified_date", "latest_verified_year", "unknown_year", "unavailable"]
    latest_verified_year: int | None
    latest_verified_date: date | None
    unknown_year_papers: int
    latest_actual_exam: Literal["unknown"] = "unknown"
    notice: str = "Only matching verified records are shown. University-wide coverage is unknown."


class Repeat(BaseModel):
    family_id: UUID
    label: str
    session_count: int
    first_year: int
    last_year: int
    examples: list[Question]


class Repeats(Page[Repeat]):
    notice: str = (
        "Counts cover distinct verified sessions with a known year. "
        "Past repetition does not guarantee future questions."
    )


class FamilyFilter(Pagination):
    subject_id: UUID


class Family(BaseModel):
    id: UUID
    subject_id: UUID
    label: str
    revision: int
    review_status: str
    question_ids: list[UUID]


class Confirm(Command):
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def explicit(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Explicit human decision required")
        return value


class Group(Confirm):
    syllabus_version_id: UUID
    label: ShortText
    question_ids: list[UUID] = Field(min_length=2, max_length=100)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(set(self.question_ids)) != len(self.question_ids):
            raise ValueError("Duplicate question")
        return self


class Replace(Group):
    revision: Revision


class Withdraw(Confirm):
    revision: Revision
