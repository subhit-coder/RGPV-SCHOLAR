"""Expose precisely what the verified corpus supports, including unknown chronology."""

from collections.abc import Mapping, Sequence
from typing import Any

import sqlalchemy as sa
from fastapi import HTTPException

from app.pyq import repository as repo
from app.pyq import schemas as m

type Row = Mapping[str, Any]


def check_scope(conn: sa.Connection, filters: m.Filters) -> None:
    if not conn.scalar(repo.scope_check(filters)):
        raise HTTPException(404, "Selection unavailable")


def questions(conn: sa.Connection, f: m.Filters) -> m.Questions:
    check_scope(conn, f)
    query = repo.filtered(f).order_by(*repo.ordering(repo.QUESTIONS.c))
    rows = conn.execute(query.limit(f.limit + 1).offset(f.offset)).mappings().all()
    return m.Questions(
        items=[m.Question.model_validate(r) for r in rows[: f.limit]],
        limit=f.limit,
        offset=f.offset,
        has_more=len(rows) > f.limit,
    )


def latest(conn: sa.Connection, f: m.Filters) -> m.Latest:
    check_scope(conn, f)
    return latest_page(conn.execute(repo.latest(f)).mappings().all(), f)


def repeats(conn: sa.Connection, f: m.Filters) -> m.Repeats:
    check_scope(conn, f)
    return repeats_page(conn.execute(repo.repeat_rows(f)).mappings().all(), f)


def latest_page(rows: Sequence[Row], f: m.Filters) -> m.Latest:
    summary = rows[0]
    year = summary["latest_verified_year"]
    unknown = summary["unknown_year_papers"]
    day = None if summary["year_only"] else summary["candidate_date"]
    if year is None:
        status = "unknown_year" if unknown else "unavailable"
    else:
        status = "latest_verified_date" if day else "latest_verified_year"
    return m.Latest(
        status=status,
        latest_verified_year=year,
        latest_verified_date=day,
        unknown_year_papers=unknown,
        items=[m.Question.model_validate(r) for r in rows[: f.limit] if r["id"] is not None],
        limit=f.limit,
        offset=f.offset,
        has_more=len(rows) > f.limit,
    )


def repeats_page(rows: Sequence[Row], f: m.Filters) -> m.Repeats:
    groups = {}
    for row in rows:
        key = row["family_id"]
        if key not in groups:
            groups[key] = m.Repeat(
                family_id=key,
                label=row["family_label"],
                session_count=row["session_count"],
                first_year=row["first_year"],
                last_year=row["last_year"],
                examples=[],
            )
        groups[key].examples.append(m.Question.model_validate(row))
    return m.Repeats(
        items=list(groups.values())[: f.limit],
        limit=f.limit,
        offset=f.offset,
        has_more=len(groups) > f.limit,
    )
