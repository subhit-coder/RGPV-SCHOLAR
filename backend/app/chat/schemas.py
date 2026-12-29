"""Only the server supplies roles, answer text, context and references."""

import unicodedata
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.retrieval.schemas import QuestionText
from app.review.schemas import Revision
from app.routing.schemas import Exam, Result


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Named(Input):
    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def clean(cls, value: str) -> str:
        if not value.strip() or any(unicodedata.category(c).startswith("C") for c in value):
            raise ValueError("Enter a title")
        return value.strip()


class Create(Named):
    syllabus_version_id: UUID


class Rename(Named):
    revision: Revision


class Chat(Input):
    conversation_id: UUID
    turn_id: UUID
    revision: Revision
    question: QuestionText
    unit_id: UUID | None = None
    topic_id: UUID | None = None
    exam: Exam | None = None

    @field_validator("exam")
    @classmethod
    def selected(cls, value: Exam | None) -> Exam | None:
        if value is not None and not value.model_dump(exclude_none=True):
            raise ValueError("Empty exam selection")
        return value

    def options(self) -> dict:
        return self.model_dump(
            mode="json", include={"unit_id", "topic_id", "exam"}, exclude_none=True
        )


class Conversation(BaseModel):
    id: UUID
    syllabus_version_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
    revision: Revision
    available: bool


class HistoryQuery(Input):
    limit: int = Field(default=5, ge=1, le=10)
    before: Annotated[int, Field(gt=0, le=9223372036854775807)] | None = None


class Turn(BaseModel):
    turn_id: UUID
    revision: Revision
    created_at: datetime
    question: str
    response: Result | None
    source_changed: bool
    context_turn_id: UUID | None = None
    history_tokens: int = Field(ge=0, le=128)


class History(BaseModel):
    conversation: Conversation
    turns: list[Turn]
    next_before: int | None


class Receipt(BaseModel):
    conversation: Conversation
    turn: Turn
    replayed: bool
