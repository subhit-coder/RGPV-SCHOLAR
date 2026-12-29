"""Separate process liveness from database readiness."""

from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app.db.session import readiness_error

router = APIRouter(prefix="/health", tags=["Health"])


class Liveness(BaseModel):
    status: Literal["ok"]


@router.get("/live")
async def live() -> Liveness:
    """Return a minimal response if the HTTP process can serve requests."""
    return Liveness(status="ok")


class Readiness(BaseModel):
    status: Literal["ready", "unavailable"]


@router.get("/ready", responses={503: {"model": Readiness}})
def ready(request: Request, response: Response) -> Readiness:
    """Run a blocking SQL probe in FastAPI's worker thread pool."""
    response.headers["Cache-Control"] = "no-store"
    if readiness_error(request.app.state.db_engine, require_api_schema=True) is not None:
        response.status_code = 503
        return Readiness(status="unavailable")
    return Readiness(status="ready")
