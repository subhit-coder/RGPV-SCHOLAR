"""Bounded, process-local HTTP telemetry without request content."""

import asyncio
import json
import logging
from collections import Counter
from threading import Lock
from time import monotonic
from typing import Literal

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)
_PREFIXES = (
    ("/v1/auth", "auth"),
    ("/v1/admin", "staff"),
    ("/v1/review", "staff"),
    ("/v1/catalog", "catalog"),
    ("/v1/pyq", "catalog"),
    ("/v1/chat", "study"),
    ("/v1/conversations", "study"),
    ("/v1/query", "study"),
    ("/v1/retrieval", "study"),
    ("/v1/answers", "study"),
    ("/v1/vision", "image"),
    ("/v1/uploads/images", "image"),
)
type Outcome = Literal["2xx", "3xx", "4xx", "5xx", "interrupted"]
_CLASSES: dict[int, Outcome] = {2: "2xx", 3: "3xx", 4: "4xx", 5: "5xx"}


def _family(scope: Scope) -> str:
    # Only framework-owned route templates, never a URL, query, ID, header or payload.
    template = getattr(scope.get("route"), "path", "")
    if not isinstance(template, str):
        return "other"
    if template == "/health/ready":
        return "db_readiness"
    if template == "/health/live":
        return "liveness"
    for prefix, family in _PREFIXES:
        if template == prefix or template.startswith(prefix + "/"):
            return family
    return "other"


def _latency(elapsed: float) -> str:
    for ceiling, label in ((0.05, "lt50"), (0.25, "lt250"), (1, "lt1000"), (5, "lt5000")):
        if elapsed < ceiling:
            return label
    return "gte5000"


class RequestCounts:
    """Process-local bounded histogram. No HTTP export."""

    def __init__(self) -> None:
        self._counts: Counter[tuple[str, Outcome, str]] = Counter()
        self._lock = Lock()

    def observe(self, scope: Scope, outcome: Outcome, elapsed: float) -> None:
        with self._lock:
            self._counts[(_family(scope), outcome, _latency(elapsed))] += 1

    def drain(self) -> list[dict[str, int | str]]:
        with self._lock:
            counts, self._counts = self._counts, Counter()
        return [
            {"family": family, "outcome": outcome, "latency_ms_bucket": bucket, "count": count}
            for (family, outcome, bucket), count in sorted(counts.items())
        ]

    def flush(self) -> None:
        counts = self.drain()
        if counts:
            logger.info("http_request_counts %s", json.dumps(counts, separators=(",", ":")))

    async def run(self) -> None:
        while True:
            await asyncio.sleep(60)
            self.flush()


class RequestMonitoring:
    def __init__(self, app: ASGIApp, counters: RequestCounts) -> None:
        self.app = app
        self.counters = counters

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = monotonic()
        status: int | None = None
        outcome: Outcome = "interrupted"

        async def observe_start(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, observe_start)
            if status is not None:
                outcome = _CLASSES.get(status // 100, "interrupted")
        except Exception:
            if status is None:
                outcome = "5xx"
            raise
        finally:
            self.counters.observe(scope, outcome, monotonic() - start)
