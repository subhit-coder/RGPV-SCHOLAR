"""Supabase identities and versioned academic catalog."""

from datetime import date
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Created, Record, auth_users


class Profile(Created, Base):
    __tablename__ = "profiles"
    id: Mapped[UUID] = mapped_column(
        sa.ForeignKey(auth_users.c.id, ondelete="CASCADE"), primary_key=True
    )
    display_name: Mapped[str | None] = mapped_column(sa.String(120))
    language: Mapped[str] = mapped_column(server_default="en")
    __table_args__ = (sa.CheckConstraint("language IN ('en','hi','hinglish')", name="language"),)


class Role(Base):
    __tablename__ = "roles"
    name: Mapped[str] = mapped_column(primary_key=True)
    __table_args__ = (
        sa.CheckConstraint("name IN ('student','reviewer','admin','uploader')", name="role"),
    )


class UserRole(Created, Base):
    __tablename__ = "user_roles"
    user_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.profiles.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(sa.ForeignKey("scholar.roles.name"), primary_key=True)


class CatalogEntry(Record):
    code: Mapped[str] = mapped_column(sa.String(64), unique=True)
    name: Mapped[str]


class UploadAuthorization(Base):
    """Singleton operator binding. Never exposed through the API."""

    __tablename__ = "upload_authorization"
    singleton: Mapped[bool] = mapped_column(primary_key=True, server_default=sa.true())
    user_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.profiles.id", ondelete="CASCADE"), unique=True
    )
    email: Mapped[str]
    __table_args__ = (
        sa.CheckConstraint("singleton", name="singleton"),
        sa.CheckConstraint("email=lower(btrim(email)) AND email<>''", name="normalized_email"),
    )


class Branch(CatalogEntry, Base):
    __tablename__ = "branches"
    __table_args__ = (sa.CheckConstraint("btrim(code) <> '' AND btrim(name) <> ''", name="labels"),)


class Semester(Record, Base):
    __tablename__ = "semesters"
    number: Mapped[int] = mapped_column(sa.SmallInteger, unique=True)
    __table_args__ = (sa.CheckConstraint("number BETWEEN 1 AND 8", name="number"),)


class Subject(CatalogEntry, Base):
    __tablename__ = "subjects"
    __table_args__ = (sa.CheckConstraint("btrim(code) <> '' AND btrim(name) <> ''", name="labels"),)


class SyllabusVersion(Record, Base):
    __tablename__ = "syllabus_versions"
    branch_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.branches.id"))
    semester_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.semesters.id"))
    subject_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.subjects.id"), index=True)
    scheme: Mapped[str]
    effective_from: Mapped[date | None]
    document_version_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.document_versions.id")
    )
    status: Mapped[str] = mapped_column(server_default="draft")
    __table_args__ = (
        sa.UniqueConstraint("branch_id", "semester_id", "subject_id", "scheme"),
        sa.CheckConstraint("btrim(scheme) <> ''", name="scheme"),
        sa.CheckConstraint("status IN ('draft','published','withdrawn')", name="status"),
        sa.CheckConstraint(
            "status <> 'published' OR document_version_id IS NOT NULL", name="source"
        ),
    )


class Unit(Record, Base):
    __tablename__ = "units"
    syllabus_version_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.syllabus_versions.id"))
    number: Mapped[int] = mapped_column(sa.SmallInteger)
    title: Mapped[str]
    __table_args__ = (
        sa.UniqueConstraint("syllabus_version_id", "number"),
        sa.UniqueConstraint("id", "syllabus_version_id"),
        sa.CheckConstraint("number > 0 AND btrim(title) <> ''", name="label"),
    )


class Topic(Record, Base):
    __tablename__ = "topics"
    unit_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.units.id"))
    position: Mapped[int]
    title: Mapped[str]
    __table_args__ = (
        sa.UniqueConstraint("unit_id", "position"),
        sa.UniqueConstraint("id", "unit_id"),
        sa.CheckConstraint("position > 0 AND btrim(title) <> ''", name="label"),
    )
