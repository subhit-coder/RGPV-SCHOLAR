"""One lazy generator per API process. A timed-out task retains its slot until done."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

from fastapi import HTTPException

from app.rag import assets, chain
from app.rag.model import LocalQwen, Model
from app.retrieval.schemas import Passage

TIMEOUT = 65


class Answerer:
    def __init__(self):
        self._slot = BoundedSemaphore(1)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="answers")
        self._model: Model | None = None

    def _run(self, question: str, passages: list[Passage]) -> chain.Outcome:
        if os.getenv("SCHOLAR_RAG_MODEL", assets.MODEL) != assets.MODEL:
            raise ValueError("Unsupported local model")
        if self._model is None:
            self._model = LocalQwen()
        return chain.run(self._model, question, passages)

    def answer(self, question: str, items: list[Passage]) -> chain.Outcome:
        eligible = chain.candidates(question, items)
        if not eligible:
            return chain.Outcome("insufficient_evidence")
        if not self._slot.acquire(blocking=False):
            raise HTTPException(503, "Answer generator busy", headers={"Retry-After": "5"})
        try:
            future = self._pool.submit(self._run, question, eligible)
        except RuntimeError:
            self._slot.release()
            return chain.Outcome("unavailable")
        future.add_done_callback(lambda _: self._slot.release())
        try:
            return future.result(timeout=TIMEOUT)
        except TimeoutError:
            future.cancel()
            return chain.Outcome("timeout")
        except Exception:
            # Neither prompt content nor provider exceptions may leave the process.
            return chain.Outcome("unavailable")

    def close(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)
        self._model = None
