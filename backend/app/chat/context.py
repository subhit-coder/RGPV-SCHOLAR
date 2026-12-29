"""Resolve explicit follow-ups from one compact focus. Never concatenate a transcript."""

import re
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

from fastapi import HTTPException
from tokenizers import CompiledTokenizer, Tokenizer

from app.chat.schemas import Chat, Turn
from app.indexing.assets import verify
from app.pyq.schemas import ExamTerms
from app.rag import assets
from app.rag.chain import SUSPICIOUS
from app.routing.classify import IMAGE, LATEST, UNIT, intent_text
from app.routing.schemas import Exam, Query
from app.routing.service import examples

HISTORY_LIMIT = 128
FOLLOW = re.compile(
    r"\b(?:it|its|that|this|them|those|these|same|above|again|more details|another example|"
    r"give an example|give examples|isko|ise|iska|iski|uska|usko|isme|iske|"
    r"wahi|dobara|aur batao|example do|example bhi do|detail me)\b"
    r"|इसका|इसे|इसकी|इसके|उसका|उसे|दोबारा|फिर से|उदाहरण दो"
)
ORDINAL = re.compile(
    r"\b(first|second|third|last|pehla|pehli|dusra|doosra|teesra)\s+(?:one|question|wala|wali)"
    r"|(?:question|number|sawal|प्रश्न|सवाल)\s*(?:no\.?|#|नंबर)?\s*(\d{1,2})\b"
    r"|(पहला|दूसरा|तीसरा|आखिरी)\s*(?:वाला|प्रश्न|सवाल)"
)
CHOICES = {
    "first": 1,
    "pehla": 1,
    "pehli": 1,
    "पहला": 1,
    "second": 2,
    "dusra": 2,
    "doosra": 2,
    "दूसरा": 2,
    "third": 3,
    "teesra": 3,
    "तीसरा": 3,
    "last": -1,
    "आखिरी": -1,
}


@lru_cache(maxsize=1)
def tokenizer() -> CompiledTokenizer:
    path = assets.directory() / "tokenizer.json"
    verify(path, *assets.FILES["tokenizer.json"])
    return Tokenizer.from_file(str(path)).compile()


def focus(text: str) -> tuple[str, int]:
    """An extractive topic summary. Keep a whole question or first sentence, never a cut token."""
    try:
        for candidate in (text, re.split(r"(?<=[?!.।])\s+", text, maxsplit=1)[0]):
            size = len(tokenizer().encode(candidate, add_special_tokens=False).ids)
            if 0 < size <= HISTORY_LIMIT and not SUSPICIOUS.search(candidate):
                return candidate, size
    except Exception:
        raise HTTPException(503, "Context tokenizer unavailable") from None
    return "", 0


@dataclass(frozen=True)
class Prepared:
    query: Query
    anchor: str | None = None
    parent: UUID | None = None
    tokens: int = 0
    clarification: str | None = None


def follows(body: Chat) -> bool:
    text = intent_text(body.question)
    return bool(
        not body.exam
        and not UNIT.search(text)
        and not IMAGE.search(text)
        and not LATEST.search(text)
        and not SUSPICIOUS.search(text)
        and (FOLLOW.search(text) or ORDINAL.search(text))
    )


def prepare(
    body: Chat, scope: dict, last: Turn | None = None, anchor: str | None = None
) -> Prepared:
    current = Query(**scope, question=body.question, **body.options())
    plain = Prepared(current)
    if not follows(body):
        return plain
    text = intent_text(body.question)
    ordinal = ORDINAL.search(text)
    previous = last.response if last else None
    unresolved = Prepared(current, clarification="Specify the topic or select a verified question.")
    if not previous:
        return unresolved
    if previous.records and previous.records.items:
        filters = previous.applied_filters
        if body.topic_id or (body.unit_id and body.unit_id != filters.unit_id):
            return unresolved
        page = examples(previous.records)
        pick = previous.explained_question_id
        if ordinal:
            word, number, hindi = ordinal.groups()
            index = int(number) if number else CHOICES[word or hindi]
            if index == -1 and not previous.records.has_more:
                index = len(page)
            if not 1 <= index <= len(page):
                return unresolved
            pick = page[index - 1].id
        elif not pick and len(page) == 1 and not previous.records.has_more:
            pick = page[0].id
        if not pick:
            return unresolved
        exam = Exam(
            **filters.model_dump(include=set(ExamTerms.model_fields)),
            mode=previous.exam_mode,
            question_id=pick,
        )
        return Prepared(
            Query(**scope, question=body.question, exam=exam, unit_id=filters.unit_id),
            parent=last.turn_id,
        )
    if ordinal or not previous.explanation or previous.explanation.status != "answered":
        return unresolved
    ref = previous.explanation.citations[0]
    if (body.unit_id and body.unit_id != ref.unit_id) or (
        body.topic_id and body.topic_id != ref.topic_id
    ):
        return unresolved
    summary, tokens = focus(anchor or last.question)
    if not summary:
        return unresolved
    # A repeated request re-runs retrieval. Other follow-ups retain the new wording.
    repeat = re.fullmatch(
        r"(?:explain (?:it|this|that)(?: again)?|(?:isko|ise) (?:dobara )?samjhao|"
        r"इसे (?:फिर से )?समझाओ)[?.!।]*",
        text,
    )
    prompt = summary if repeat else f"{summary} — {body.question}"
    if len(prompt) > 1500:
        return unresolved
    return Prepared(
        Query(
            **scope, question=prompt, unit_id=ref.unit_id, topic_id=body.topic_id or ref.topic_id
        ),
        anchor=summary,
        parent=last.turn_id,
        tokens=tokens,
    )
