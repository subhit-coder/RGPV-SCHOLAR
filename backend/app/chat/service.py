"""Atomic message pairs, bounded history, replay and source-aware reloads."""

from collections.abc import Callable
from hashlib import sha256
from uuid import UUID

import sqlalchemy as sa
from fastapi import HTTPException

from app.auth.provider import Identity
from app.auth.repository import request_connection
from app.chat import context
from app.chat import repository as repo
from app.chat import schemas as m
from app.routing import service as routing
from app.routing.schemas import Query, Records, Result


def fingerprint(records: Records) -> str:
    return sha256(records.model_dump_json().encode()).hexdigest()


def snapshot(result: Result, prepared: context.Prepared) -> dict:
    # Keep exact quotation text once. Rehydrate the exam page only if it still matches.
    response = result.model_dump(mode="json", exclude={"records"})
    refs = []
    answer = result.explanation
    content = result.message
    if answer and answer.status == "answered":
        content = answer.answer
        refs.extend(response["explanation"]["citations"])
        response["explanation"]["answer"] = None
    digest = None
    if result.records is not None:
        digest = fingerprint(result.records)
        for item in routing.examples(result.records):
            refs.append(
                item.model_dump(
                    mode="json",
                    include={"id", "document_version_id", "document_revision", "page_number"},
                )
            )
    return dict(
        reply=content or "Verified examination records.",
        refs=refs,
        result=dict(
            response=response,
            records_digest=digest,
            anchor=prepared.anchor,
            context_turn_id=str(prepared.parent) if prepared.parent else None,
            history_tokens=prepared.tokens,
        ),
    )


def restore(conn: sa.Connection, row: dict, available: bool) -> m.Turn:
    saved = row["result"]
    response = Result.model_validate(saved["response"])
    changed = not row["quote_visible"] or not available
    if not changed and saved["records_digest"]:
        try:
            records = routing.LOOKUP[response.exam_mode](conn, response.applied_filters)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            changed = True
        else:
            changed = fingerprint(records) != saved["records_digest"]
            response.records = records
    if not changed and response.explanation and response.explanation.status == "answered":
        response.explanation.answer = row["reply"]
    return m.Turn(
        turn_id=row["turn_id"],
        revision=row["revision"],
        created_at=row["created_at"],
        question=row["question"],
        response=None if changed else response,
        source_changed=changed,
        context_turn_id=saved["context_turn_id"],
        history_tokens=saved["history_tokens"],
    )


def history(conn: sa.Connection, target: UUID, page: m.HistoryQuery) -> m.History:
    chat, _ = repo.get(conn, target)
    rows = repo.read(conn, target, before=page.before, limit=page.limit + 1)
    turns = [restore(conn, row, chat.available) for row in rows[: page.limit]]
    return m.History(
        conversation=chat,
        turns=turns,
        next_before=turns[-1].revision if len(rows) > page.limit else None,
    )


def receipt(
    conn: sa.Connection, chat: m.Conversation, body: m.Chat, row: dict, *, replayed: bool
) -> m.Receipt:
    if row["question"] != body.question or row["options"] != body.options():
        raise HTTPException(409, "A different request used this turn ID.")
    return m.Receipt(conversation=chat, turn=restore(conn, row, chat.available), replayed=replayed)


def send(
    engine: sa.Engine | None, user: Identity, body: m.Chat, route: Callable[[Query], Result]
) -> m.Receipt:
    target = body.conversation_id
    last = anchor = None
    with request_connection(engine, user) as conn:
        conn.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        chat, scope = repo.get(conn, target)
        existing = repo.read(conn, target, turn=body.turn_id)
        if existing:
            return receipt(conn, chat, body, existing[0], replayed=True)
        if body.revision != chat.revision:
            raise HTTPException(409, "Conversation changed. Reload.")
        if not chat.available:
            raise HTTPException(404, "Syllabus unavailable")
        if context.follows(body) and (recent := repo.read(conn, target)):
            last = restore(conn, recent[0], chat.available)
            anchor = recent[0]["result"]["anchor"]

    prepared = context.prepare(body, scope, last, anchor)
    result = (
        routing.clarify(prepared.clarification) if prepared.clarification else route(prepared.query)
    )
    values = snapshot(result, prepared)
    with request_connection(engine, user) as conn:
        conn.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        repo.write(
            conn,
            "append",
            target,
            expected=chat.revision,
            scope=chat.syllabus_version_id,
            turn=body.turn_id,
            question=body.question,
            options=body.options(),
            **values,
        )
        updated, _ = repo.get(conn, target)
        saved = repo.read(conn, target, turn=body.turn_id)[0]
        duplicate = saved["result"]["response"]["request_id"] != str(result.request_id)
        reply = receipt(conn, updated, body, saved, replayed=duplicate)
        if not duplicate and reply.turn.source_changed:
            raise HTTPException(409, "Academic evidence changed. Retry.")
        return reply
