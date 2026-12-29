"""Shared PostgreSQL mapping conventions. Supabase owns the external identity table."""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "scholar"

# Keep the reference target out of the application's DDL and Alembic metadata.
auth_users = sa.Table(
    "users", sa.MetaData(), sa.Column("id", sa.Uuid, primary_key=True), schema="auth"
)


class Base(DeclarativeBase):
    metadata = sa.MetaData(
        schema=SCHEMA,
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "pk": "pk_%(table_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        },
    )
    type_annotation_map = {datetime: sa.DateTime(timezone=True), str: sa.Text()}


class Created:
    created_at: Mapped[datetime] = mapped_column(server_default=sa.func.now())


class Record(Created):
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=sa.func.gen_random_uuid())


class Review:
    review_status: Mapped[str] = mapped_column(
        sa.Text,
        sa.CheckConstraint("review_status IN ('draft','approved','rejected')", name="review"),
        server_default="draft",
    )
    reviewed_by: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.profiles.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None]
