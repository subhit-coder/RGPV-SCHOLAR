"""Original paper records and independently reviewed mappings."""

from datetime import date
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Created, Record, Review


class ExamPaper(Review, Created, Base):
    __tablename__ = "exam_papers"
    # A paper is one revision of a source document. Its ID also scopes page references.
    document_version_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.document_versions.id"), primary_key=True
    )
    subject_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.subjects.id"))
    session_label: Mapped[str]
    session_date: Mapped[date | None]
    exam_year: Mapped[int | None] = mapped_column(
        sa.CheckConstraint(
            "exam_year BETWEEN 1000 AND 9999 AND "
            "(session_date IS NULL OR exam_year=extract(year FROM session_date))",
            name="year",
        )
    )
    exam_type: Mapped[str]
    paper_code: Mapped[str | None]
    __table_args__ = (
        sa.CheckConstraint("btrim(session_label) <> '' AND btrim(exam_type) <> ''", name="labels"),
        sa.Index("ix_exam_session", "subject_id", "exam_type", "session_date"),
        sa.Index("ix_exam_label", "subject_id", "session_label"),
    )


class ExamQuestion(Review, Record, Base):
    __tablename__ = "exam_questions"
    paper_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.exam_papers.document_version_id"))
    number: Mapped[str]
    raw_text: Mapped[str]
    approved_text: Mapped[str | None]
    marks: Mapped[Decimal | None] = mapped_column(sa.Numeric(6, 2))
    page_number: Mapped[int]
    __table_args__ = (
        sa.UniqueConstraint("paper_id", "number"),
        sa.ForeignKeyConstraint(
            ["paper_id", "page_number"],
            ["scholar.document_pages.document_version_id", "scholar.document_pages.page_number"],
        ),
        sa.CheckConstraint("marks >= 0 AND marks <> 'NaN'::numeric", name="marks"),
        sa.CheckConstraint("btrim(number) <> ''", name="number"),
        sa.CheckConstraint(
            "review_status <> 'approved' OR coalesce(btrim(approved_text), '') <> ''",
            name="approved_text",
        ),
        sa.Index("ix_question_filter", "paper_id", "review_status", "marks"),
    )


class QuestionUnitMapping(Review, Created, Base):
    __tablename__ = "question_unit_mappings"
    question_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.exam_questions.id"), primary_key=True
    )
    unit_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.units.id"), primary_key=True)
    confidence: Mapped[Decimal | None] = mapped_column(sa.Numeric(4, 3))
    rationale: Mapped[str | None]
    __table_args__ = (
        sa.CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence"),
        sa.Index("ix_unit_questions", "unit_id", "review_status"),
    )


class QuestionFamily(Review, Record, Base):
    __tablename__ = "question_families"
    subject_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.subjects.id"))
    label: Mapped[str]
    __table_args__ = (sa.UniqueConstraint("subject_id", "label"),)


class QuestionFamilyMember(Review, Created, Base):
    __tablename__ = "question_family_members"
    family_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.question_families.id"), primary_key=True
    )
    question_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.exam_questions.id"), primary_key=True, index=True
    )
