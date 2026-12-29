"""Private PDF endpoints. Authorize before consuming multipart bodies."""

import asyncio
from collections.abc import AsyncGenerator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.api.admin import Database
from app.api.auth import User, require_roles, write_guard
from app.catalog.schemas import Page, Pagination
from app.storage import repository as repo
from app.storage import service
from app.storage.client import LIMIT, PDF, Storage, StorageError
from app.storage.validation import Metadata, check_file

router = APIRouter(prefix="/v1/admin", tags=["Private documents"])
MAX_BODY = LIMIT + 65536
FORM = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file", "title", "kind", "rights"],
                    "properties": {
                        "file": {"type": "string", "format": "binary"},
                        "kind": {"type": "string", "enum": ["syllabus", "exam", "notes"]},
                        "title": {"type": "string"},
                        "rights": {"type": "string", "minLength": 12},
                        "source_url": {"type": "string", "format": "uri"},
                        "document_id": {"type": "string", "format": "uuid"},
                    },
                }
            }
        },
    }
}


def storage_client(request: Request) -> Storage:
    storage = request.app.state.storage
    if storage is None:
        raise HTTPException(503, "Private storage unavailable")
    return storage


async def bounded(request: Request) -> AsyncGenerator[bytes]:
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BODY:
            raise HTTPException(413, "Upload too large")
        yield chunk


async def read_form(request: Request) -> tuple[Metadata, bytes]:
    if (
        request.headers.get("content-type", "").split(";")[0].strip().lower()
        != "multipart/form-data"
    ):
        raise HTTPException(415, "Expected multipart form")
    length = request.headers.get("content-length", "0")
    if len(length) > 20 or not length.isascii() or not length.isdigit():
        raise HTTPException(400, "Invalid content length")
    if int(length) > MAX_BODY:
        raise HTTPException(413, "Upload too large")
    parser = MultiPartParser(
        request.headers, bounded(request), max_files=1, max_fields=5, max_part_size=4096
    )
    try:
        form = await parser.parse()
    except MultiPartException:
        raise HTTPException(422, "Malformed document form") from None
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile) or len(form.multi_items()) != len(form):
            raise HTTPException(422, "Expected one PDF and unique metadata fields")
        try:
            meta = Metadata.model_validate({k: v for k, v in form.items() if k != "file"})
        except ValidationError:
            raise HTTPException(422, "Invalid document metadata") from None
        data = await file.read(LIMIT + 1)
        check_file(file.filename or "", file.content_type or "", data)
        return meta, data
    finally:
        await form.close()


@router.get("/uploads")
def tickets(db: Database, query: Annotated[Pagination, Query()]) -> Page[repo.Ticket]:
    return repo.list_uploads(db, query)


@router.get("/documents")
def documents(db: Database, query: Annotated[repo.Filter, Query()]) -> Page[repo.DocumentInfo]:
    return repo.list_documents(db, query)


@router.post(
    "/documents",
    status_code=201,
    openapi_extra=FORM,
    dependencies=[Depends(write_guard), Depends(require_roles("uploader"))],
)
async def upload_pdf(request: Request, user: User) -> repo.DocumentInfo:
    storage = storage_client(request)
    slots = request.app.state.upload_slots
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Upload capacity reached", headers={"Retry-After": "10"})
    try:
        try:
            async with asyncio.timeout(45):
                meta, data = await read_form(request)
        except TimeoutError:
            raise HTTPException(408, "Upload timed out") from None
        if meta.document_id is not None:
            raise HTTPException(403, "Uploader can only add new documents")
        return await run_in_threadpool(
            service.upload, request.app.state.db_engine, user, storage, meta, data
        )
    except StorageError:
        raise HTTPException(
            503, "Private storage unavailable. Retry the same file and metadata."
        ) from None
    finally:
        slots.release()


@router.get(
    "/documents/{version_id}/download",
    response_class=Response,
    responses={200: {"content": {PDF: {"schema": {"type": "string", "format": "binary"}}}}},
    dependencies=[Depends(require_roles("admin"))],
)
def download_pdf(request: Request, user: User, version_id: UUID) -> Response:
    try:
        data = service.download(
            request.app.state.db_engine, user, storage_client(request), version_id
        )
    except StorageError:
        raise HTTPException(503, "Private file unavailable") from None
    return pdf_attachment(version_id, data)


def pdf_attachment(version_id: UUID, data: bytes) -> Response:
    return Response(
        data,
        media_type=PDF,
        headers={
            "Content-Disposition": f'attachment; filename="{version_id}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "private, no-store",
        },
    )
