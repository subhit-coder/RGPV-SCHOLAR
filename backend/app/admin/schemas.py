"""Typed admin contracts. Only the database can assign roles, status and actor IDs."""

from datetime import date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.catalog.schemas import Pagination

type Code = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9() ./-]*$", max_length=64)]
type Name = Annotated[str, Field(min_length=1, max_length=200)]
type Scheme = Annotated[str, Field(min_length=1, max_length=180)]
type SemesterNumber = Annotated[int, Field(ge=1, le=8, strict=True)]
type UnitTitle = Annotated[str, Field(min_length=1, max_length=300)]
type TopicTitle = Annotated[str, Field(min_length=1, max_length=500)]
type State = Literal["draft", "published", "withdrawn"]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Patch(Command):
    revision: int = Field(ge=1, le=4294967295, strict=True)

    @model_validator(mode="after")
    def require_changes(self) -> Self:
        changed = self.model_fields_set - {"revision"}
        if not changed or any(getattr(self, k) is None for k in changed - {"effective_from"}):
            raise ValueError("Supply changes and the current revision")
        return self


class LabelCreate(Command):
    code: Code
    name: Name


class LabelPatch(Patch):
    code: Code | None = None
    name: Name | None = None


class SemesterCreate(Command):
    number: SemesterNumber


class SemesterPatch(Patch):
    number: SemesterNumber


class VersionCreate(Command):
    branch_id: UUID
    semester_id: UUID
    subject_id: UUID
    scheme: Scheme
    effective_from: date | None = None
    document_version_id: UUID | None = None


class VersionPatch(Patch):
    scheme: Scheme | None = None
    effective_from: date | None = None
    document_version_id: UUID | None = None


class UnitCreate(Command):
    syllabus_version_id: UUID
    number: int = Field(ge=1, le=32767, strict=True)
    title: UnitTitle


class UnitPatch(Patch):
    title: UnitTitle


class TopicCreate(Command):
    unit_id: UUID
    position: int = Field(ge=1, le=2147483647, strict=True)
    title: TopicTitle


class TopicPatch(Patch):
    title: TopicTitle


class Record(BaseModel):
    id: UUID
    revision: int


class Label(Record):
    code: str
    name: str


class Semester(Record):
    number: int


class Version(Record):
    branch_id: UUID
    semester_id: UUID
    subject_id: UUID
    scheme: str
    effective_from: date | None
    document_version_id: UUID | None
    status: State


class Unit(Record):
    syllabus_version_id: UUID
    number: int
    title: str


class Topic(Record):
    unit_id: UUID
    position: int
    title: str


class Source(BaseModel):
    id: UUID
    title: str
    revision: int
    publication_status: Literal["unpublished", "published"]


class Audit(BaseModel):
    id: UUID
    actor_id: UUID | None
    action: str
    target_type: str
    target_id: UUID | None
    created_at: datetime
    fields: list[str] | None


class Lookup(Pagination):
    id: UUID | None = None


class Versions(Lookup):
    branch_id: UUID | None = None
    semester_id: UUID | None = None
    subject_id: UUID | None = None
    status: State | None = None


class Units(Lookup):
    syllabus_version_id: UUID


class Topics(Lookup):
    unit_id: UUID


class AuditQuery(Pagination):
    target_id: UUID | None = None
    actor_id: UUID | None = None
