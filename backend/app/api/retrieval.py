"""Bearer-only search. Keep question text out of URLs and access logs."""

from fastapi import APIRouter, Request

from app.api.auth import User
from app.retrieval.schemas import Results, Search
from app.retrieval.service import search

router = APIRouter(prefix="/v1/retrieval", tags=["Academic retrieval"])


@router.post("/search")
def retrieve(request: Request, user: User, body: Search) -> Results:
    state = request.app.state
    state.retrieval_attempts.check(str(user.user_id))
    return search(state.db_engine, user, state.query_encoder, body)
