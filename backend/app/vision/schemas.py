"""The upload response is a transcription proposal, never an automatically trusted question."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, model_validator

from app.retrieval.schemas import QuestionText
from app.routing.schemas import Exam, Query, Result


class Recognition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["text", "flow", "diagram_unclear", "too_long"]
    text: str = Field(max_length=1500)


class Preview(BaseModel):
    status: Literal["confirm", "choose_question", "unreadable", "crop_required", "describe_diagram"]
    message: str
    candidates: list[str] = Field(default_factory=list)
    upload_token: str | None = None
    expires_at: datetime | None = None
    kind: Literal["text", "flow"] | None = None


class Solve(BaseModel):
    model_config = ConfigDict(extra="forbid")
    upload_token: SecretStr = Field(min_length=1, max_length=1024)
    confirmed: StrictBool
    question_number: int | None = Field(default=None, strict=True, ge=1, le=10)
    question: QuestionText
    branch_id: UUID
    semester: int = Field(strict=True, ge=1, le=8)
    subject_id: UUID
    syllabus_version_id: UUID
    unit_id: UUID | None = None
    topic_id: UUID | None = None
    exam: Exam | None = None

    @model_validator(mode="after")
    def checked(self) -> Self:
        if not self.confirmed:
            raise ValueError("Check the transcription first")
        self.query()
        return self

    def query(self) -> Query:
        return Query.model_validate(
            self.model_dump(exclude={"upload_token", "confirmed", "question_number"})
        )


class Solution(BaseModel):
    method: Literal["equation", "flow", "academic", "clarification"]
    status: Literal["solved", "answered", "partial", "insufficient_evidence", "clarification"]
    steps: list[str] = Field(default_factory=list)
    conclusion: str | None = None
    result: Result | None = None
