"""Bearer-authenticated, single-turn answers from one selected syllabus."""

from fastapi import APIRouter, Request

from app.api.auth import User
from app.rag.schemas import Answer, Question
from app.rag.service import ask

router = APIRouter(prefix="/v1/answers", tags=["Academic answers"])


def run_answer(state, user: User, body: Question) -> Answer:
    state.answer_attempts.check(str(user.user_id))
    state.retrieval_attempts.check(str(user.user_id))
    return ask(state.db_engine, user, state.query_encoder, state.answerer, body)


@router.post("")
def answer(request: Request, user: User, body: Question) -> Answer:
    return run_answer(request.app.state, user, body)
