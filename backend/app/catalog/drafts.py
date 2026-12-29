"""Development operator import of reviewed catalog metadata. No files or publication."""

import argparse
from pathlib import Path
from typing import Self
from uuid import UUID

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.config import Settings
from app.db.session import build_engine
from app.models.activity import AuditLog
from app.models.catalog import Branch, Semester, Subject, SyllabusVersion

PILOT = Path(__file__).resolve().parents[2] / "pilots" / "aiml-sem5.json"


class DraftConflict(Exception):
    """Reject the entire batch if an existing record needs manual reconciliation."""


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Label(Fields):
    code: str = Field(max_length=64, pattern=r"^[A-Z0-9][A-Z0-9() ./-]*$")
    name: str = Field(min_length=1, max_length=200)


class Course(Label):
    source_page: int = Field(ge=1)
    focus_unit: int | None = Field(default=None, ge=1, le=32767)


class Pilot(Fields):
    branch: Label
    semester: int = Field(ge=1, le=8)
    scheme: str = Field(min_length=1, max_length=180)
    # This is a citation only. The importer never follows or downloads external links.
    source_url: str = Field(
        max_length=2048,
        pattern=r"^https://www\.rgpv\.ac\.in/UC/frm_download_file\.aspx\?Filepath=[A-Za-z0-9%+_./-]+\.pdf$",
    )
    subjects: list[Course] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def unique_codes(self) -> Self:
        if len({s.code for s in self.subjects}) != len(self.subjects):
            raise ValueError("Duplicate subject code")
        return self


def label_id(conn: sa.Connection, model: type[Branch] | type[Subject], label: Label) -> UUID:
    row = conn.execute(
        sa.select(model.id, model.name).where(model.code == label.code).with_for_update()
    ).one_or_none()
    if row:
        if row.name != label.name:
            raise DraftConflict("Code already has a different name")
        return row.id
    return conn.scalar(
        sa.insert(model).values(code=label.code, name=label.name).returning(model.id)
    )


def stage(conn: sa.Connection, pilot: Pilot) -> int:
    """Serialize concurrent batches and reject partial overwrites. Caller owns the transaction."""
    conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    conn.exec_driver_sql("SET LOCAL statement_timeout = '10s'")
    conn.exec_driver_sql("SELECT pg_advisory_xact_lock(7246198302)")
    branch = label_id(conn, Branch, pilot.branch)
    semester = conn.scalar(sa.select(Semester.id).where(Semester.number == pilot.semester))
    if semester is None:
        semester = conn.scalar(
            sa.insert(Semester).values(number=pilot.semester).returning(Semester.id)
        )
    created = 0
    for course in pilot.subjects:
        subject = label_id(conn, Subject, course)
        keys = dict(branch_id=branch, semester_id=semester, subject_id=subject, scheme=pilot.scheme)
        details = {
            "source_url": pilot.source_url,
            "source_page": course.source_page,
            "focus_unit": course.focus_unit,
            "scope": "reference_only",
        }
        v = SyllabusVersion
        existing = conn.execute(
            sa.select(v.id, v.status, v.document_version_id).filter_by(**keys).with_for_update()
        ).one_or_none()
        if existing:
            previous = conn.scalar(
                sa.select(AuditLog.details).where(
                    AuditLog.target_type == "syllabus_version",
                    AuditLog.target_id == existing.id,
                    AuditLog.action == "catalog.draft_created",
                )
            )
            if (
                existing.status != "draft"
                or existing.document_version_id is not None
                or previous != details
            ):
                raise DraftConflict("Existing version or source needs review")
            continue
        version = conn.scalar(sa.insert(v).values(**keys, status="draft").returning(v.id))
        conn.execute(
            sa.insert(AuditLog).values(
                action="catalog.draft_created",
                target_type="syllabus_version",
                target_id=version,
                details=details,
            )
        )
        created += 1
    return created


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Write the reviewed development pilot")
    args = parser.parse_args()
    try:
        pilot = Pilot.model_validate_json(PILOT.read_bytes())
    except OSError, ValidationError:
        print("Invalid pilot metadata. Check the local manifest.")
        return 2
    if not args.apply:
        for course in pilot.subjects:
            print(
                f"{pilot.branch.code} semester {pilot.semester}: {course.code} {course.name}"
                f" (source page {course.source_page}, focus unit {course.focus_unit or 'unset'})"
            )
        print("Metadata preview only. No database or document access.")
        return 0
    settings = Settings()
    if settings.app_env != "development" or not settings.supabase_db_user:
        return 2
    engine = build_engine(settings)
    if engine is None:
        return 2
    try:
        with engine.begin() as conn:
            if conn.scalar(sa.text("SELECT version_num FROM scholar.alembic_version")) not in {
                "0003_catalog",
                "0004_admin",
                "0005_storage",
                "0006_extraction",
                "0007_review",
                "0008_indexing",
                "0009_retrieval",
                "0010_answers",
                "0011_pyq",
                "0012_chat",
            }:
                raise DraftConflict("Unexpected development schema")
            created = stage(conn, pilot)
            if stage(conn, pilot):
                raise DraftConflict("Repeat import failed")
        print(f"Private drafts created: {created}. Unchanged: {len(pilot.subjects) - created}.")
        print("Repeat import checked. No documents stored or published.")
    except DraftConflict as exc:
        print(f"{exc}. No changes committed.")
        return 1
    except sa.exc.SQLAlchemyError:
        print("Draft transaction failed. Check the database before retrying.")
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
