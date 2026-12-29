"""Read verified exam records and manage human-reviewed similarity groups."""

from typing import Annotated
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Query

from app.api.auth import guarded
from app.api.catalog import Database
from app.api.review import Staff
from app.catalog.schemas import Page
from app.catalog.service import page
from app.pyq import repository as repo
from app.pyq import schemas as m
from app.pyq import service

router = APIRouter(prefix="/v1", tags=["Verified PYQs"])
FAMILIES = "/review/question-families"
Selection = Annotated[m.Filters, Query()]


@router.get("/pyq/questions")
def questions(db: Database, query: Selection) -> m.Questions:
    return service.questions(db, query)


@router.get("/pyq/latest")
def latest(db: Database, query: Selection) -> m.Latest:
    return service.latest(db, query)


@router.get("/pyq/repeats")
def repeated(db: Database, query: Selection) -> m.Repeats:
    return service.repeats(db, query)


@router.get(FAMILIES)
def families(db: Staff, query: Annotated[m.FamilyFilter, Query()]) -> Page[m.Family]:
    c = repo.FAMILIES.c
    statement = (
        sa.select(repo.FAMILIES).where(c.subject_id == query.subject_id).order_by(c.label, c.id)
    )
    return page(db, statement, m.Family.model_validate, query.limit, query.offset)


@router.post(FAMILIES, dependencies=guarded, status_code=201)
def create_family(db: Staff, body: m.Group) -> m.Family:
    return repo.review(db, body)


@router.patch(FAMILIES + "/{family_id}", dependencies=guarded)
def replace_family(db: Staff, family_id: UUID, body: m.Replace) -> m.Family:
    return repo.review(db, body, family_id)


@router.post(FAMILIES + "/{family_id}/withdraw", dependencies=guarded)
def withdraw_family(db: Staff, family_id: UUID, body: m.Withdraw) -> m.Family:
    return repo.review(db, body, family_id)
