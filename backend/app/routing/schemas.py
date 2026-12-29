"""Student input, validated routing decisions and evidence returned by each workflow."""

from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.pyq.schemas import ExamTerms, Filters, Latest, Questions, Repeats
from app.rag.schemas import Answer
from app.retrieval.schemas import QuestionText

type Mode = Literal["questions", "latest", "repeats"]
type Route = Literal["concept", "pyq", "mixed", "clarification", "image", "missing_information"]
type Records = Questions | Latest | Repeats


class Exam(ExamTerms):
    mode: Mode | None = None
    question_id: UUID | None = None


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: QuestionText | None = None
    input_kind: Literal["text", "image"] = "text"
    branch_id: UUID | None = None
    semester: int | None = Field(default=None, strict=True, ge=1, le=8)
    subject_id: UUID | None = None
    syllabus_version_id: UUID | None = None
    unit_id: UUID | None = None
    topic_id: UUID | None = None
    exam: Exam | None = None

    @model_validator(mode="after")
    def has_question(self) -> Self:
        if self.input_kind == "text" and self.question is None:
            raise ValueError("Text required")
        if self.exam and not self.exam.model_dump(exclude_none=True):
            raise ValueError("Select a filter or a mode")
        return self


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    route: Route
    message: str | None = None
    unit_number: int | None = None
    subject: str | None = None
    exam: Exam | None = None
    concept: str | None = None


class Result(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID = Field(default_factory=uuid4)
    route: Route
    status: Literal["answered", "partial", "clarification", "insufficient_evidence", "unavailable"]
    message: str | None = None
    exam_mode: Mode | None = None
    applied_filters: Filters | None = None
    records: Records | None = None
    explanation: Answer | None = None
    explained_question_id: UUID | None = None
