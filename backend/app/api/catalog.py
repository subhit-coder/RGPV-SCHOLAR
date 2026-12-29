"""Read-only selectors for an authenticated academic catalog."""

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import Field

from app.api.auth import User
from app.auth.repository import request_connection
from app.catalog import repository as repo
from app.catalog import service
from app.catalog.schemas import Entry, Outline, Page, Pagination, Semester, Version

router = APIRouter(
    prefix="/v1/catalog",
    tags=["Academic catalog"],
    responses={401: {"description": "Sign in again"}, 503: {"description": "Service unavailable"}},
)


class BranchFilter(Pagination):
    branch_id: UUID


class SemesterFilter(BranchFilter):
    semester: int = Field(ge=1, le=8)


class SubjectFilter(SemesterFilter):
    subject_id: UUID


def active_connection(request: Request, user: User) -> Iterator[sa.Connection]:
    with request_connection(request.app.state.db_engine, user) as conn:
        conn.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        yield conn


Database = Annotated[sa.Connection, Depends(active_connection, scope="function")]


@router.get("/branches")
def list_branches(db: Database, query: Annotated[Pagination, Query()]) -> Page[Entry]:
    return service.page(db, repo.branches(), Entry.model_validate, query.limit, query.offset)


@router.get("/semesters")
def list_semesters(db: Database, query: Annotated[BranchFilter, Query()]) -> Page[Semester]:
    return service.page(
        db, repo.semesters(query.branch_id), Semester.model_validate, query.limit, query.offset
    )


@router.get("/subjects")
def list_subjects(db: Database, query: Annotated[SemesterFilter, Query()]) -> Page[Entry]:
    return service.page(
        db,
        repo.subjects(query.branch_id, query.semester),
        Entry.model_validate,
        query.limit,
        query.offset,
    )


@router.get("/versions")
def list_versions(db: Database, query: Annotated[SubjectFilter, Query()]) -> Page[Version]:
    return service.page(
        db,
        repo.schemes(query.branch_id, query.semester, query.subject_id),
        service.version,
        query.limit,
        query.offset,
    )


@router.get("/versions/{version_id}", responses={404: {"description": "Syllabus unavailable"}})
def syllabus(db: Database, version_id: UUID) -> Outline:
    return service.assemble(repo.read_outline(db, version_id, None))


@router.get(
    "/versions/{version_id}/units/{number}", responses={404: {"description": "Unit unavailable"}}
)
def syllabus_unit(
    db: Database, version_id: UUID, number: Annotated[int, Path(ge=1, le=32767)]
) -> Outline:
    return service.assemble(repo.read_outline(db, version_id, number))
