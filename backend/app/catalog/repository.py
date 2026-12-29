"""Bound queries against the two session-filtered PostgreSQL views."""

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa

from app.db.base import SCHEMA

# Views stay outside Base.metadata so schema creation cannot turn them into tables.
_FIELDS = (
    "id",
    "scheme",
    "effective_from",
    "branch_id",
    "branch_code",
    "branch_name",
    "semester",
    "subject_id",
    "subject_code",
    "subject_name",
    "document_version_id",
    "revision",
    "source_title",
)
_OUTLINE = ("unit_id", "unit_number", "unit_title", "topic_id", "topic_position", "topic_title")
versions = sa.table("catalog_versions", *(sa.column(k) for k in _FIELDS), schema=SCHEMA)
outline = sa.table("catalog_outline", *(sa.column(k) for k in _FIELDS + _OUTLINE), schema=SCHEMA)


def branches() -> sa.Select:
    c = versions.c
    return (
        sa.select(c.branch_id.label("id"), c.branch_code.label("code"), c.branch_name.label("name"))
        .distinct()
        .order_by(c.branch_code, c.branch_id)
    )


def semesters(branch_id: UUID) -> sa.Select:
    c = versions.c
    return (
        sa.select(c.semester.label("number"))
        .where(c.branch_id == branch_id)
        .distinct()
        .order_by(c.semester)
    )


def subjects(branch_id: UUID, semester: int) -> sa.Select:
    c = versions.c
    return (
        sa.select(
            c.subject_id.label("id"), c.subject_code.label("code"), c.subject_name.label("name")
        )
        .where(c.branch_id == branch_id, c.semester == semester)
        .distinct()
        .order_by(c.subject_code, c.subject_id)
    )


def schemes(branch_id: UUID, semester: int, subject_id: UUID) -> sa.Select:
    c = versions.c
    return (
        sa.select(versions)
        .where(c.branch_id == branch_id, c.semester == semester, c.subject_id == subject_id)
        .order_by(c.effective_from.desc().nulls_last(), c.scheme, c.id)
    )


def read_page(
    conn: sa.Connection, query: sa.Select, limit: int, offset: int
) -> Sequence[sa.RowMapping]:
    return conn.execute(query.limit(limit + 1).offset(offset)).mappings().all()


def read_outline(
    conn: sa.Connection, version_id: UUID, unit_number: int | None
) -> Sequence[sa.RowMapping]:
    c = outline.c
    query = sa.select(outline).where(c.id == version_id)
    if unit_number is not None:
        query = query.where(c.unit_number == unit_number)
    return conn.execute(query.order_by(c.unit_number, c.topic_position)).mappings().all()
