"""Translate ordered catalog rows into a version-specific syllabus."""

from collections.abc import Callable, Mapping, Sequence
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from fastapi import HTTPException

from app.catalog import repository as repo
from app.catalog.schemas import Entry, Outline, Page, Source, Topic, Unit, Version

type Row = Mapping[str, Any]


def version(row: Row) -> Version:
    return Version(
        id=row["id"],
        scheme=row["scheme"],
        effective_from=row["effective_from"],
        branch=Entry(id=row["branch_id"], code=row["branch_code"], name=row["branch_name"]),
        semester=row["semester"],
        subject=Entry(id=row["subject_id"], code=row["subject_code"], name=row["subject_name"]),
        source=Source(
            document_version_id=row["document_version_id"],
            revision=row["revision"],
            title=row["source_title"],
        ),
    )


def page[T](
    conn: sa.Connection, query: sa.Select, convert: Callable[[Row], T], limit: int, offset: int
) -> Page[T]:
    rows = repo.read_page(conn, query, limit, offset)
    return Page(
        items=[convert(row) for row in rows[:limit]],
        limit=limit,
        offset=offset,
        has_more=len(rows) > limit,
    )


def assemble(rows: Sequence[Row]) -> Outline:
    if not rows:
        raise HTTPException(404, "Published syllabus or unit unavailable")
    units: dict[UUID, Unit] = {}
    for row in rows:
        uid = row["unit_id"]
        if uid is None:
            continue
        if uid not in units:
            units[uid] = Unit(id=uid, number=row["unit_number"], title=row["unit_title"], topics=[])
        if row["topic_id"] is not None:
            units[uid].topics.append(
                Topic(id=row["topic_id"], position=row["topic_position"], title=row["topic_title"])
            )
    return Outline(**version(rows[0]).model_dump(), units=list(units.values()))
