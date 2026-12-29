"""Parameterized PostgreSQL projections. Rank and count only within the requested scope."""

from uuid import UUID

import sqlalchemy as sa
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import ARRAY

from app.catalog.repository import outline
from app.db.base import SCHEMA
from app.pyq import schemas as m

QUESTIONS = sa.table(
    "pyq_questions", *(sa.column(k) for k in m.Question.model_fields), schema=SCHEMA
)
FAMILIES = sa.table(
    "review_pyq_families", *(sa.column(k) for k in m.Family.model_fields), schema=SCHEMA
)
WRITE = sa.text("""
    SELECT scholar.review_pyq_family(:target,:revision,:scope,:label,:members,:confirmed)
""").bindparams(
    sa.bindparam("target", type_=sa.Uuid),
    sa.bindparam("revision", type_=sa.BigInteger),
    sa.bindparam("scope", type_=sa.Uuid),
    sa.bindparam("label", type_=sa.Text),
    sa.bindparam("members", type_=ARRAY(sa.Uuid)),
)


def scope_check(f: m.Filters) -> sa.Select:
    c = outline.c
    q = (
        sa.select(1)
        .select_from(outline)
        .where(
            c.id == f.syllabus_version_id,
            c.branch_id == f.branch_id,
            c.semester == f.semester,
            c.subject_id == f.subject_id,
        )
    )
    if f.unit_id is not None:
        q = q.where(c.unit_id == f.unit_id)
    return sa.select(q.exists())


def filtered(f: m.Filters) -> sa.Select:
    c = QUESTIONS.c
    q = sa.select(QUESTIONS).where(
        c.branch_id == f.branch_id,
        c.semester == f.semester,
        c.subject_id == f.subject_id,
        c.syllabus_version_id == f.syllabus_version_id,
    )
    for column, value in [
        (c.exam_year, f.year),
        (c.marks, f.marks),
        (c.family_id, f.family_id),
        (c.document_version_id, f.document_version_id),
    ]:
        if value is not None:
            q = q.where(column == value)
    for column, value in [(c.session_label, f.session), (c.exam_type, f.exam_type)]:
        if value is not None:
            q = q.where(sa.func.lower(sa.func.btrim(column)) == sa.func.lower(value))
    if f.contains is not None:
        q = q.where(sa.func.strpos(sa.func.lower(c.question_text), sa.func.lower(f.contains)) > 0)
    if f.unit_id is not None:
        q = q.where(f.unit_id == sa.any_(c.unit_ids))
    return q


def ordering(c):
    return (
        c.exam_year.desc().nulls_last(),
        c.session_date.desc().nulls_last(),
        c.session_label,
        c.exam_type,
        c.document_version_id,
        c.page_number,
        c.number,
        c.id,
    )


def latest(f: m.Filters) -> sa.Select:
    # Preserve ties. A year-only record prevents claiming a single latest day within its year.
    data = filtered(f).cte("matches")
    c = data.c
    newest = sa.select(sa.func.max(c.exam_year)).scalar_subquery()
    stats = sa.select(
        sa.func.max(c.exam_year).label("latest_verified_year"),
        sa.func.max(c.session_date).filter(c.exam_year == newest).label("candidate_date"),
        sa.func.count().filter(c.exam_year == newest, c.session_date.is_(None)).label("year_only"),
        sa.func.count(sa.distinct(c.document_version_id))
        .filter(c.exam_year.is_(None))
        .label("unknown_year_papers"),
    ).cte("stats")
    s = stats.c
    rows = (
        sa.select(data)
        .join(stats, c.exam_year == s.latest_verified_year)
        .where(sa.or_(s.year_only > 0, c.session_date == s.candidate_date))
        .order_by(*ordering(c))
        .limit(f.limit + 1)
        .offset(f.offset)
        .subquery()
    )
    return (
        sa.select(stats, rows)
        .select_from(stats.outerjoin(rows, sa.true()))
        .order_by(*ordering(rows.c))
    )


def repeat_rows(f: m.Filters) -> sa.Select:
    # A repeated subpart or two paper variants in one sitting contribute one example.
    c = QUESTIONS.c
    per_session = (
        sa.func.row_number()
        .over(
            partition_by=(
                c.family_id,
                c.exam_year,
                sa.func.lower(sa.func.btrim(c.session_label)),
                sa.func.lower(sa.func.btrim(c.exam_type)),
            ),
            order_by=ordering(c),
        )
        .label("within_session")
    )
    hits = (
        filtered(f)
        .where(c.family_id.is_not(None), c.exam_year.is_not(None))
        .add_columns(per_session)
        .cte("hits")
    )
    c = hits.c
    examples = (
        sa.select(
            hits,
            sa.func.row_number()
            .over(partition_by=c.family_id, order_by=ordering(c))
            .label("example_no"),
        )
        .where(c.within_session == 1)
        .cte("examples")
    )
    c = examples.c
    total = sa.func.count()
    groups = (
        sa.select(
            c.family_id.label("group_id"),
            total.label("session_count"),
            sa.func.min(c.exam_year).label("first_year"),
            sa.func.max(c.exam_year).label("last_year"),
        )
        .group_by(c.family_id)
        .having(total >= 2)
        .order_by(total.desc(), sa.func.max(c.exam_year).desc(), c.family_id)
        .limit(f.limit + 1)
        .offset(f.offset)
        .cte("groups_page")
    )
    g = groups.c
    return (
        sa.select(examples, groups)
        .join(groups, c.family_id == g.group_id)
        .where(c.example_no <= 2)
        .order_by(g.session_count.desc(), g.last_year.desc(), g.group_id, c.example_no)
    )


def review(conn: sa.Connection, body: m.Group | m.Withdraw, target: UUID | None = None) -> m.Family:
    group = body if isinstance(body, m.Group) else None
    values = dict(
        target=target,
        revision=getattr(body, "revision", None),
        scope=group.syllabus_version_id if group else None,
        label=group.label if group else None,
        members=group.question_ids if group else None,
        confirmed=body.confirmed,
    )
    try:
        result = conn.scalar(WRITE, values)
    except sa.exc.DBAPIError as exc:
        state = getattr(exc.orig, "sqlstate", None)
        if state == "42501":
            raise HTTPException(403, "Staff permission required") from None
        if state in {"P0001", "23505", "23503", "55P03", "40001", "40P01"}:
            raise HTTPException(
                409, "Check scope, sessions, membership and current revision"
            ) from None
        if state in {"22023", "23514", "22P02"}:
            raise HTTPException(422, "Invalid review fields") from None
        raise
    row = conn.execute(sa.select(FAMILIES).where(FAMILIES.c.id == result)).mappings().one()
    return m.Family.model_validate(row)
