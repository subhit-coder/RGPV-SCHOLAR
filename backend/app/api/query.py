"""Authenticated, single-turn query routing."""

import logging
from time import monotonic

from fastapi import APIRouter, Request

from app.api.answers import run_answer
from app.api.auth import User
from app.routing.schemas import Query, Result
from app.routing.service import execute

router = APIRouter(prefix="/v1/query", tags=["Academic routing"])
logger = logging.getLogger(__name__)


@router.post("")
def query(request: Request, user: User, body: Query) -> Result:
    started = monotonic()
    state = request.app.state
    state.query_attempts.check(str(user.user_id))
    result = execute(state.db_engine, user, body, lambda q: run_answer(state, user, q))
    logger.info(
        "request=%s route=%s status=%s elapsed_ms=%d",
        result.request_id,
        result.route,
        result.status,
        1000 * (monotonic() - started),
    )
    return result
