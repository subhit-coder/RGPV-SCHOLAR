"""Split a single human-selected range at a time. Never infer subject boundaries."""

import re
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass

TARGET = 384
MAX_CHARS = 3000
OVERLAP = 40
MAX_CHUNKS = 512
MAX_INPUT = 300000
MAX_TOTAL_TOKENS = 160000
BREAKS = (re.compile(r"\n\s*\n"), re.compile(r"[.!?।॥]\s+"), re.compile(r"\s+"))


class LimitError(ValueError):
    """Input requires a smaller index selection."""


@dataclass(frozen=True)
class Span:
    section_number: int
    start_char: int
    end_char: int
    tokens: int
    body: str


def end_of_piece(text: str, start: int, count: Callable[[str], int]) -> int:
    limit = min(start + MAX_CHARS, len(text))
    if count(text[start:limit]) > TARGET:
        lo, hi = start, limit
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if count(text[start:mid]) <= TARGET:
                lo = mid
            else:
                hi = mid
        limit = lo
    if limit == len(text):
        return limit
    # Prefer a late paragraph boundary, then a sentence, then whitespace.
    for pattern in BREAKS:
        matches = list(pattern.finditer(text, start + ((limit - start) * 2) // 3, limit))
        if matches:
            return matches[-1].end()
    while limit > start and (
        unicodedata.category(text[limit]).startswith("M") or text[limit - 1] in ("\u094d", "\u200d")
    ):
        limit -= 1
    return limit


def split(section: dict, count: Callable[[str], int]) -> Iterator[Span]:
    text = section["body"]
    offset = section["start_char"]
    if not text.strip() or len(text) != section["end_char"] - offset:
        raise LimitError("Invalid selection")
    start = previous = 0
    while previous < len(text):
        end = end_of_piece(text, start, count)
        if end <= previous:
            raise LimitError("No safe boundary")
        body = text[start:end]
        tokens = count(body)
        if not body.strip() or not 1 <= tokens <= 512:
            raise LimitError("Invalid passage")
        yield Span(section["section_number"], offset + start, offset + end, tokens, body)
        previous = end
        start = end
        if end == len(text):
            break
        # Overlap only whole words. Always consume at least half the previous span.
        low = max(end - min(len(body) // 2, 256), 0)
        for match in re.finditer(r"\S+", text[low:end]):
            candidate = low + match.start()
            if (
                candidate
                and text[candidate - 1].isspace()
                and count(text[candidate:end]) <= OVERLAP
            ):
                start = candidate
                break


def plan(sections: list[dict], count: Callable[[str], int]) -> list[Span]:
    if not 1 <= len(sections) <= 500 or sum(len(s["body"]) for s in sections) > MAX_INPUT:
        raise LimitError("Selection limit")
    spans = []
    total = 0
    for n, section in enumerate(sections):
        if section["section_number"] != n:
            raise LimitError("Invalid section sequence")
        for span in split(section, count):
            total += span.tokens
            if len(spans) >= MAX_CHUNKS or total > MAX_TOTAL_TOKENS:
                raise LimitError("Index job limit")
            spans.append(span)
    return spans
