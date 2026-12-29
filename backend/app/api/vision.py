"""Authenticated, bounded in-memory photo recognition followed by explicit confirmation."""

import asyncio
from collections.abc import AsyncGenerator

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from app.api.auth import Me, User, guarded
from app.api.query import query as route_query
from app.auth.repository import request_connection
from app.routing.classify import classify
from app.routing.schemas import Query, Result
from app.routing.service import resolve
from app.vision import confirmation, worker
from app.vision.schemas import Preview, Solution, Solve
from app.vision.solve import solve

router = APIRouter(prefix="/v1", tags=["Question images"])
BODY_LIMIT = worker.MAX_BYTES + 16384
FORM = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["image"],
                    "additionalProperties": False,
                    "properties": {"image": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}


class ImageForm(MultiPartParser):
    # Entire request is capped before this threshold. No spool may roll to disk.
    spool_max_size = BODY_LIMIT + 1
    complete = False
    header_size = 0

    def on_end(self):
        self.complete = True

    def charge(self, size: int):
        self.header_size += size
        if self.header_size > 8192:
            raise MultiPartException("Part headers too large")

    def on_header_field(self, data: bytes, start: int, end: int):
        self.charge(end - start)
        super().on_header_field(data, start, end)

    def on_header_value(self, data: bytes, start: int, end: int):
        self.charge(end - start)
        super().on_header_value(data, start, end)

    def on_header_end(self):
        self.charge(32)
        super().on_header_end()


async def bounded(request: Request) -> AsyncGenerator[bytes]:
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > BODY_LIMIT:
            raise HTTPException(413, "Image upload too large")
        yield chunk


async def read_image(request: Request) -> tuple[bytes, str]:
    header = request.headers.get("content-type", "")
    if len(header) > 512 or header.partition(";")[0].lower().strip() != "multipart/form-data":
        raise HTTPException(415, "Expected a multipart image")
    length = request.headers.get("content-length", "0")
    if len(length) > 20 or not length.isascii() or not length.isdigit():
        raise HTTPException(400, "Invalid content length")
    if int(length) > BODY_LIMIT:
        raise HTTPException(413, "Image upload too large")
    parser = ImageForm(request.headers, bounded(request), max_files=1, max_fields=0)
    try:
        async with asyncio.timeout(20):
            form = await parser.parse()
            image = form.get("image")
            if (
                not parser.complete
                or len(form.multi_items()) != 1
                or not isinstance(image, UploadFile)
            ):
                raise HTTPException(422, "Expected one complete image")
            data = await image.read(worker.MAX_BYTES + 1)
            return data, worker.check_image(image.filename or "", image.content_type or "", data)
    except TimeoutError:
        raise HTTPException(408, "Image upload timed out") from None
    except ValueError, MultiPartException, ClientDisconnect:
        raise HTTPException(422, "Invalid image form") from None
    finally:
        # Also close incomplete parts on a stream limit, disconnect or cancellation.
        for part in parser._files_to_close_on_error:
            part.close()


@router.post("/uploads/images", dependencies=guarded, openapi_extra=FORM, status_code=201)
async def upload(request: Request, user: User, account: Me) -> Preview:
    state = request.app.state
    state.image_attempts.check(str(user.user_id))
    if not state.image_slots.acquire(blocking=False):
        raise HTTPException(503, "Image recognition busy", headers={"Retry-After": "3"})
    try:
        data, fmt = await read_image(request)
        result = await run_in_threadpool(worker.read_image, data, fmt)
        del data
        return confirmation.preview(result, state.image_key, user)
    finally:
        state.image_slots.release()


@router.post("/vision/solve", dependencies=guarded)
def answer_image(request: Request, user: User, account: Me, body: Solve) -> Solution:
    state = request.app.state
    kind = confirmation.check(body, state.image_key, user)

    def check_scope(query: Query) -> None:
        state.query_attempts.check(str(user.user_id))
        with request_connection(state.db_engine, user) as conn:
            conn.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
            if isinstance(resolve(conn, query, classify(query)), Result):
                raise HTTPException(422, "Check the selected syllabus and unit")

    return solve(body.query(), kind, lambda q: route_query(request, user, q), check_scope)
