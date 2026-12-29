"""Use only fixed view names and a typed, bound PostgreSQL command."""

from dataclasses import dataclass
from uuid import UUID

import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy.dialects.postgresql import JSONB

from app.admin import schemas as m
from app.catalog.schemas import Page
from app.db.base import SCHEMA


@dataclass(frozen=True)
class Resource[T: BaseModel]:
    name: str
    model: type[T]
    order: str

    @property
    def view(self):
        return sa.table(
            "admin_" + self.name, *(sa.column(k) for k in self.model.model_fields), schema=SCHEMA
        )


branches = Resource("branches", m.Label, "code")
semesters = Resource("semesters", m.Semester, "number")
subjects = Resource("subjects", m.Label, "code")
versions = Resource("versions", m.Version, "scheme")
units = Resource("units", m.Unit, "number")
topics = Resource("topics", m.Topic, "position")
sources = Resource("sources", m.Source, "title")
audit = Resource("audit", m.Audit, "created_at")

WRITE = sa.text("SELECT scholar.write_catalog(:resource, :item, :expected, :fields)").bindparams(
    sa.bindparam("resource", type_=sa.Text),
    sa.bindparam("item", type_=sa.Uuid),
    sa.bindparam("expected", type_=sa.BigInteger),
    sa.bindparam("fields", type_=JSONB),
)


def listing[T: BaseModel](
    conn: sa.Connection, resource: Resource[T], params: m.Pagination
) -> Page[T]:
    view = resource.view
    query = sa.select(view)
    for key, value in params.model_dump(exclude={"limit", "offset"}, exclude_none=True).items():
        query = query.where(view.c[key] == value)
    order = view.c[resource.order]
    if resource is audit:
        order = order.desc()
    rows = (
        conn.execute(query.order_by(order, view.c.id).limit(params.limit + 1).offset(params.offset))
        .mappings()
        .all()
    )
    return Page(
        items=[resource.model.model_validate(row) for row in rows[: params.limit]],
        limit=params.limit,
        offset=params.offset,
        has_more=len(rows) > params.limit,
    )


def find[T: BaseModel](conn: sa.Connection, resource: Resource[T], item: UUID) -> T | None:
    view = resource.view
    row = conn.execute(sa.select(view).where(view.c.id == item)).mappings().one_or_none()
    return resource.model.model_validate(row) if row else None


def write(
    conn: sa.Connection, resource: Resource, item: UUID | None, expected: int | None, fields: dict
) -> UUID:
    return conn.scalar(
        WRITE, {"resource": resource.name, "item": item, "expected": expected, "fields": fields}
    )
