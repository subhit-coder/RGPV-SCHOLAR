"""Public catalog response models. Private document fields never cross the API."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Pagination(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(25, ge=1, le=100)
    offset: int = Field(0, ge=0, le=100000)


class Entry(BaseModel):
    id: UUID
    code: str
    name: str


class Semester(BaseModel):
    number: int


class Source(BaseModel):
    document_version_id: UUID
    revision: int
    title: str


class Version(BaseModel):
    id: UUID
    scheme: str
    effective_from: date | None
    branch: Entry
    semester: int
    subject: Entry
    source: Source


class Topic(BaseModel):
    id: UUID
    position: int
    title: str


class Unit(BaseModel):
    id: UUID
    number: int
    title: str
    topics: list[Topic]


class Outline(Version):
    units: list[Unit]


class Page[T](BaseModel):
    items: list[T]
    limit: int
    offset: int
    has_more: bool
