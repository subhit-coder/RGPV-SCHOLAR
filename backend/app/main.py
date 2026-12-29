"""ASGI application factory for Uvicorn and tests."""

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from threading import BoundedSemaphore

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.admin import router as admin_router
from app.api.answers import router as answers_router
from app.api.auth import AuthAttempts
from app.api.auth import router as auth_router
from app.api.catalog import router as catalog_router
from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.extraction import router as extraction_router
from app.api.health import router as health_router
from app.api.indexing import router as indexing_router
from app.api.pyq import router as pyq_router
from app.api.query import router as query_router
from app.api.retrieval import router as retrieval_router
from app.api.review import router as review_router
from app.api.vision import router as vision_router
from app.auth.provider import SupabaseAuth
from app.core.config import Settings
from app.core.logging import configure_logging
from app.core.monitoring import RequestCounts, RequestMonitoring
from app.db.session import build_engine
from app.rag.provider import Answerer
from app.retrieval.queries import QueryEncoder
from app.storage.client import Storage

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a fresh app with validated settings and explicitly registered routes."""
    settings = settings if settings is not None else Settings()
    configure_logging()
    local_docs = settings.app_env in {"development", "test"}
    if settings.supabase_db_user and settings.supabase_db_user.partition(".")[0] != "scholar_api":
        raise ValueError("Use the restricted API login to serve requests")

    if not local_docs and not (
        settings.auth_url
        and settings.supabase_publishable_key
        and settings.supabase_storage_key
        and settings.web_origin.startswith("https://")
    ):
        raise ValueError(
            "Hosted API requires configured Supabase database, Auth, private Storage and HTTPS"
        )
    request_counts = RequestCounts()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = build_engine(settings)
        app.state.db_engine = engine
        app.state.query_encoder = QueryEncoder()
        app.state.answerer = Answerer()
        report = asyncio.create_task(request_counts.run())
        try:
            yield
        finally:
            report.cancel()
            with suppress(asyncio.CancelledError):
                await report
            request_counts.flush()
            await run_in_threadpool(app.state.answerer.close)
            await run_in_threadpool(app.state.query_encoder.close)
            if engine is not None:
                await run_in_threadpool(engine.dispose)

    app = FastAPI(
        title="RGPV Scholar AI",
        version="0.18.0",
        lifespan=lifespan,
        openapi_url="/openapi.json" if local_docs else None,
    )
    app.state.request_counts = request_counts
    app.state.origins = [settings.web_origin]
    if local_docs:
        app.state.origins.append("http://127.0.0.1:8000")
    app.state.secure_cookie = not local_docs or settings.web_origin.startswith("https://")
    app.state.attempts = AuthAttempts()
    app.state.retrieval_attempts = AuthAttempts("Too many search requests")
    app.state.answer_attempts = AuthAttempts("Too many answer requests", limit=6)
    app.state.query_attempts = AuthAttempts("Too many routing requests")
    app.state.upload_slots = BoundedSemaphore(2)
    app.state.image_slots = BoundedSemaphore(2)
    app.state.image_attempts = AuthAttempts("Too many image uploads", limit=6)
    app.state.image_key = secrets.token_bytes(32)
    app.state.storage = (
        Storage(settings) if settings.supabase_storage_key and settings.auth_url else None
    )
    key = settings.supabase_publishable_key
    app.state.auth = (
        SupabaseAuth(settings.auth_url, key.get_secret_value() if key else None)
        if settings.auth_url
        else None
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app.state.origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Scholar-Client"],
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_body(request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default validation payload can echo passwords and one-time tokens.
        return JSONResponse(status_code=422, content={"detail": "Invalid request fields"})

    @app.middleware("http")
    async def no_auth_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith(
            (
                "/v1/auth",
                "/v1/catalog",
                "/v1/admin",
                "/v1/review",
                "/v1/retrieval",
                "/v1/answers",
                "/v1/pyq",
                "/v1/query",
                "/v1/conversations",
                "/v1/chat",
                "/v1/uploads/images",
                "/v1/vision",
            )
        ):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    app.add_middleware(RequestMonitoring, counters=request_counts)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(catalog_router)
    app.include_router(admin_router)
    app.include_router(documents_router)
    app.include_router(extraction_router)
    app.include_router(review_router)
    app.include_router(indexing_router)
    app.include_router(retrieval_router)
    app.include_router(answers_router)
    app.include_router(pyq_router)
    app.include_router(query_router)
    app.include_router(chat_router)
    app.include_router(vision_router)
    logger.info("Application configured for %s", settings.app_env)
    return app
