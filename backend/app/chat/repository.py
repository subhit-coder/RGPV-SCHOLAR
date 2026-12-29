"""RLS-filtered reads, one short owner-checked command and stable turn ordering."""

from uuid import UUID

import sqlalchemy as sa
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import aliased

from app.catalog.repository import versions
from app.chat import schemas as m
from app.models.activity import Conversation as C
from app.models.activity import Message

WRITE = sa.text("""
    SELECT scholar.write_chat(:op,:target,:expected,:scope,:label,:turn,
                              :question,:reply,:options,:result,:refs)
""").bindparams(
    sa.bindparam("target", type_=sa.Uuid),
    sa.bindparam("expected", type_=sa.BigInteger),
    sa.bindparam("scope", type_=sa.Uuid),
    sa.bindparam("turn", type_=sa.Uuid),
    *(sa.bindparam(k, type_=sa.Text) for k in ("op", "label", "question", "reply")),
    *(sa.bindparam(k, type_=JSONB) for k in ("options", "result", "refs")),
)


def write(conn: sa.Connection, op: str, target: UUID, **values) -> int:
    args = dict.fromkeys(
        ("expected", "scope", "label", "turn", "question", "reply", "options", "result", "refs")
    )
    try:
        return conn.scalar(WRITE, dict(op=op, target=target, **(args | values)))
    except sa.exc.DBAPIError as exc:
        code = getattr(exc.orig, "sqlstate", None)
        if code == "P0002":
            raise HTTPException(404, "Conversation or syllabus unavailable") from None
        if code == "42501":
            raise HTTPException(401, "Session expired") from None
        if code in {"23505", "P0001", "40001", "55P03", "40P01"}:
            raise HTTPException(409, "Conversation or evidence changed. Reload.") from None
        if code in {"22023", "23514"}:
            raise HTTPException(422, "Invalid conversation fields") from None
        raise


def listing() -> sa.Select:
    v = versions.c
    return (
        sa.select(
            C.id,
            C.syllabus_version_id,
            C.title,
            C.created_at,
            C.updated_at,
            C.revision,
            v.id.is_not(None).label("available"),
            v.branch_id,
            v.semester,
            v.subject_id,
        )
        .select_from(C)
        .outerjoin(versions, v.id == C.syllabus_version_id)
        .order_by(C.updated_at.desc(), C.id.desc())
    )


def get(conn: sa.Connection, target: UUID) -> tuple[m.Conversation, dict]:
    row = conn.execute(listing().where(C.id == target)).mappings().one_or_none()
    if not row:
        raise HTTPException(404, "Conversation unavailable")
    return m.Conversation.model_validate(row), {
        k: row[k] for k in ("branch_id", "semester", "subject_id", "syllabus_version_id")
    }


def pairs(
    target: UUID, turn: UUID | None = None, before: int | None = None, limit: int = 1
) -> sa.Select:
    # Bound the candidate rows before joining replies and rechecking each citation.
    candidates = sa.select(Message).where(
        Message.conversation_id == target,
        Message.role == "user",
        Message.turn_revision.is_not(None),
    )
    if turn is not None:
        candidates = candidates.where(Message.turn_id == turn)
    if before is not None:
        candidates = candidates.where(Message.turn_revision < before)
    page = candidates.order_by(Message.turn_revision.desc()).limit(limit).subquery()
    user, assistant = aliased(Message, page), aliased(Message)
    has_quote = assistant.details["response"]["explanation"]["status"].astext == "answered"
    return (
        sa.select(
            user.turn_id,
            user.turn_revision.label("revision"),
            user.created_at,
            user.content.label("question"),
            user.details.label("options"),
            assistant.content.label("reply"),
            assistant.details.label("result"),
            sa.case(
                (has_quote, sa.func.scholar.chat_quote_visible(assistant.id)), else_=True
            ).label("quote_visible"),
        )
        .select_from(user)
        .join(
            assistant,
            sa.and_(
                assistant.conversation_id == user.conversation_id,
                assistant.turn_revision == user.turn_revision,
                assistant.turn_id == user.turn_id,
                assistant.role == "assistant",
            ),
        )
        .where(assistant.conversation_id == target)
        .order_by(user.turn_revision.desc())
    )


def read(
    conn: sa.Connection,
    target: UUID,
    *,
    turn: UUID | None = None,
    before: int | None = None,
    limit: int = 1,
) -> list[dict]:
    return [dict(r) for r in conn.execute(pairs(target, turn, before, limit)).mappings()]
