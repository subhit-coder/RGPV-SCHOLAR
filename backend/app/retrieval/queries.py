"""One lazy CPU encoder per app process, with bounded waiting and no network fallback."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

from fastapi import HTTPException

from app.indexing import assets
from app.indexing.encoder import MAX_TOKENS, LocalE5

TIMEOUT = 15


class QueryEncoder:
    def __init__(self) -> None:
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="retrieval")
        self._capacity = BoundedSemaphore(2)
        self._model: LocalE5 | None = None

    def _encode(self, question: str) -> tuple[list[float], int]:
        if os.getenv("SCHOLAR_EMBEDDING_MODEL", assets.MODEL) != assets.MODEL:
            raise ValueError("Unsupported model")
        if self._model is None:
            self._model = LocalE5(assets.directory())
        count = self._model.query_tokens(question)
        if count > MAX_TOKENS:
            raise HTTPException(422, "Question exceeds the tokenizer limit")
        return self._model.embed_query(question), count

    def encode(self, question: str) -> tuple[list[float], int]:
        if not self._capacity.acquire(blocking=False):
            raise HTTPException(503, "Search busy", headers={"Retry-After": "2"})
        try:
            pending = self._worker.submit(self._encode, question)
        except RuntimeError:
            self._capacity.release()
            raise HTTPException(503, "Search unavailable") from None
        # A timed-out inference still occupies its slot until it actually finishes.
        pending.add_done_callback(lambda _: self._capacity.release())
        try:
            return pending.result(timeout=TIMEOUT)
        except HTTPException:
            raise
        except TimeoutError:
            pending.cancel()
            raise HTTPException(503, "Search timed out") from None
        except Exception:
            raise HTTPException(503, "Search unavailable") from None

    def close(self) -> None:
        self._worker.shutdown(wait=True, cancel_futures=True)
        self._model = None
