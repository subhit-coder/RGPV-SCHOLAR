"""Student search inputs and the complete public citation projection."""

import unicodedata
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

type Kind = Literal["syllabus", "notes", "exam"]


def normalize_question(value: str) -> str:
    if any(
        unicodedata.category(c).startswith("C") and c not in "\t\n\r\u200c\u200d" for c in value
    ) or not any(c.isalnum() for c in value):
        raise ValueError("Enter an academic question")
    return unicodedata.normalize("NFC", " ".join(value.split()))


QuestionText = Annotated[
    str, Field(min_length=1, max_length=1500), AfterValidator(normalize_question)
]


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid")
    branch_id: UUID
    semester: int = Field(strict=True, ge=1, le=8)
    subject_id: UUID
    syllabus_version_id: UUID
    unit_id: UUID | None = None
    topic_id: UUID | None = None
    source_kind: Kind | None = None
    question: QuestionText
    top_k: int = Field(default=5, strict=True, ge=1, le=12)

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if self.topic_id and not self.unit_id:
            raise ValueError("Select the unit for this topic")
        return self


class Passage(BaseModel):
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
    score: float = Field(ge=0.8, le=1)
    body: str


class Results(BaseModel):
    request_id: UUID
    status: Literal["matched", "insufficient_evidence"]
    items: list[Passage]
