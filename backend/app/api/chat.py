"""Private history and multi-turn chat. Write access requires the browser guard."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request, Response

from app.api.auth import User, guarded
from app.api.catalog import Database
from app.api.query import query as route_query
from app.catalog.schemas import Page, Pagination
from app.catalog.service import page
from app.chat import repository as repo
from app.chat import schemas as m
from app.chat import service

router = APIRouter(prefix="/v1", tags=["Conversations"])


@router.post("/conversations", dependencies=guarded, status_code=201)
def create(db: Database, body: m.Create) -> m.Conversation:
    target = uuid4()
    repo.write(db, "create", target, scope=body.syllabus_version_id, label=body.title)
    return repo.get(db, target)[0]


@router.get("/conversations")
def listing(db: Database, params: Annotated[Pagination, Query()]) -> Page[m.Conversation]:
    return page(db, repo.listing(), m.Conversation.model_validate, params.limit, params.offset)


@router.get("/conversations/{conversation_id}/messages")
def messages(
    db: Database, conversation_id: UUID, params: Annotated[m.HistoryQuery, Query()]
) -> m.History:
    return service.history(db, conversation_id, params)


@router.patch("/conversations/{conversation_id}", dependencies=guarded)
def rename(db: Database, conversation_id: UUID, body: m.Rename) -> m.Conversation:
    repo.write(db, "rename", conversation_id, expected=body.revision, label=body.title)
    return repo.get(db, conversation_id)[0]


@router.delete("/conversations/{conversation_id}", dependencies=guarded, status_code=204)
def delete(
    db: Database,
    conversation_id: UUID,
    revision: Annotated[int, Query(ge=0, le=9223372036854775807)],
) -> Response:
    repo.write(db, "delete", conversation_id, expected=revision)
    return Response(status_code=204)


@router.post("/chat", dependencies=guarded)
def chat(request: Request, user: User, body: m.Chat) -> m.Receipt:
    return service.send(
        request.app.state.db_engine, user, body, lambda q: route_query(request, user, q)
    )
