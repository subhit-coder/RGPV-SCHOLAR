"""Catalog administration. Session, database role, command and audit share a transaction."""

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.admin import repository as repo
from app.admin import schemas as m
from app.admin.service import apply
from app.api.auth import User, guarded
from app.auth.repository import request_connection
from app.catalog.schemas import Page
from app.models.catalog import UserRole

router = APIRouter(
    prefix="/v1/admin",
    tags=["Catalog administration"],
    responses={
        401: {"description": "Sign in again"},
        403: {"description": "Admin access required"},
        404: {"description": "Catalog record unavailable"},
        409: {"description": "Duplicate, locked, stale or missing dependency"},
        503: {"description": "Service unavailable"},
    },
)


def admin_connection(request: Request, user: User) -> Iterator[sa.Connection]:
    with request_connection(request.app.state.db_engine, user) as conn:
        conn.exec_driver_sql("SET LOCAL lock_timeout = '3s'")
        conn.exec_driver_sql("SET LOCAL statement_timeout = '8s'")
        role = conn.scalar(
            sa.select(UserRole.role).where(
                UserRole.user_id == user.user_id, UserRole.role == "admin"
            )
        )
        if role != "admin":
            raise HTTPException(403, "Admin access required")
        yield conn


Database = Annotated[sa.Connection, Depends(admin_connection, scope="function")]


@router.get("/branches")
def list_branches(db: Database, query: Annotated[m.Lookup, Query()]) -> Page[m.Label]:
    return repo.listing(db, repo.branches, query)


@router.post("/branches", status_code=201, dependencies=guarded)
def create_branch(db: Database, data: m.LabelCreate) -> m.Label:
    return apply(db, repo.branches, data)


@router.patch("/branches/{item_id}", dependencies=guarded)
def edit_branch(db: Database, item_id: UUID, data: m.LabelPatch) -> m.Label:
    return apply(db, repo.branches, data, item_id)


@router.get("/semesters")
def list_semesters(db: Database, query: Annotated[m.Lookup, Query()]) -> Page[m.Semester]:
    return repo.listing(db, repo.semesters, query)


@router.post("/semesters", status_code=201, dependencies=guarded)
def create_semester(db: Database, data: m.SemesterCreate) -> m.Semester:
    return apply(db, repo.semesters, data)


@router.patch("/semesters/{item_id}", dependencies=guarded)
def edit_semester(db: Database, item_id: UUID, data: m.SemesterPatch) -> m.Semester:
    return apply(db, repo.semesters, data, item_id)


@router.get("/subjects")
def list_subjects(db: Database, query: Annotated[m.Lookup, Query()]) -> Page[m.Label]:
    return repo.listing(db, repo.subjects, query)


@router.post("/subjects", status_code=201, dependencies=guarded)
def create_subject(db: Database, data: m.LabelCreate) -> m.Label:
    return apply(db, repo.subjects, data)


@router.patch("/subjects/{item_id}", dependencies=guarded)
def edit_subject(db: Database, item_id: UUID, data: m.LabelPatch) -> m.Label:
    return apply(db, repo.subjects, data, item_id)


@router.get("/versions")
def list_versions(db: Database, query: Annotated[m.Versions, Query()]) -> Page[m.Version]:
    return repo.listing(db, repo.versions, query)


@router.post("/versions", status_code=201, dependencies=guarded)
def create_version(db: Database, data: m.VersionCreate) -> m.Version:
    return apply(db, repo.versions, data)


@router.patch("/versions/{item_id}", dependencies=guarded)
def edit_version(db: Database, item_id: UUID, data: m.VersionPatch) -> m.Version:
    return apply(db, repo.versions, data, item_id)


@router.get("/units")
def list_units(db: Database, query: Annotated[m.Units, Query()]) -> Page[m.Unit]:
    return repo.listing(db, repo.units, query)


@router.post("/units", status_code=201, dependencies=guarded)
def create_unit(db: Database, data: m.UnitCreate) -> m.Unit:
    return apply(db, repo.units, data)


@router.patch("/units/{item_id}", dependencies=guarded)
def edit_unit(db: Database, item_id: UUID, data: m.UnitPatch) -> m.Unit:
    return apply(db, repo.units, data, item_id)


@router.get("/topics")
def list_topics(db: Database, query: Annotated[m.Topics, Query()]) -> Page[m.Topic]:
    return repo.listing(db, repo.topics, query)


@router.post("/topics", status_code=201, dependencies=guarded)
def create_topic(db: Database, data: m.TopicCreate) -> m.Topic:
    return apply(db, repo.topics, data)


@router.patch("/topics/{item_id}", dependencies=guarded)
def edit_topic(db: Database, item_id: UUID, data: m.TopicPatch) -> m.Topic:
    return apply(db, repo.topics, data, item_id)


@router.get("/sources")
def list_sources(db: Database, query: Annotated[m.Lookup, Query()]) -> Page[m.Source]:
    return repo.listing(db, repo.sources, query)


@router.get("/audit")
def list_audit(db: Database, query: Annotated[m.AuditQuery, Query()]) -> Page[m.Audit]:
    return repo.listing(db, repo.audit, query)
