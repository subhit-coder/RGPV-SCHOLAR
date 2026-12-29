"""Private student history, usage accounting and audit metadata."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Record


class Conversation(Record, Base):
    __tablename__ = "conversations"
    user_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.profiles.id", ondelete="CASCADE"))
    syllabus_version_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.syllabus_versions.id"))
    title: Mapped[str] = mapped_column(sa.String(200))
    revision: Mapped[int] = mapped_column(sa.BigInteger, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        server_default=sa.func.now(), onupdate=sa.func.now()
    )
    __table_args__ = (
        sa.CheckConstraint("btrim(title) <> ''", name="title"),
        sa.Index("ix_conversation_owner", "user_id", "updated_at", "id"),
    )


class Message(Record, Base):
    __tablename__ = "messages"
    conversation_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.conversations.id", ondelete="CASCADE")
    )
    turn_id: Mapped[UUID]
    turn_revision: Mapped[int | None] = mapped_column(sa.BigInteger)
    details: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    role: Mapped[str]
    content: Mapped[str]
    source_refs: Mapped[list[dict]] = mapped_column(JSONB, server_default="[]")
    __table_args__ = (
        sa.UniqueConstraint("conversation_id", "turn_id", "role"),
        sa.CheckConstraint("role IN ('user','assistant')", name="role"),
        sa.CheckConstraint("jsonb_typeof(source_refs) = 'array'", name="source_refs"),
        sa.Index("ix_message_history", "conversation_id", "created_at", "id"),
        sa.Index("ix_message_turn", "conversation_id", "turn_revision", "role", unique=True),
    )


class Feedback(Record, Base):
    __tablename__ = "feedback"
    # The author is the message's conversation owner. Do not accept a separate user_id.
    message_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.messages.id", ondelete="CASCADE"), unique=True
    )
    rating: Mapped[int] = mapped_column(sa.SmallInteger)
    comment: Mapped[str | None]
    __table_args__ = (sa.CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),)


class UsageLog(Record, Base):
    __tablename__ = "usage_logs"
    request_id: Mapped[UUID] = mapped_column(unique=True)
    user_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.profiles.id", ondelete="SET NULL")
    )
    route: Mapped[str]
    provider_model: Mapped[str | None]
    latency_ms: Mapped[int]
    tokens_in: Mapped[int | None]
    tokens_out: Mapped[int | None]
    estimated_usd: Mapped[Decimal | None] = mapped_column(sa.Numeric(14, 8))
    status: Mapped[str]
    __table_args__ = (
        sa.CheckConstraint("latency_ms >= 0 AND tokens_in >= 0 AND tokens_out >= 0", name="usage"),
        sa.CheckConstraint("estimated_usd >= 0 AND estimated_usd <> 'NaN'::numeric", name="cost"),
        sa.Index("ix_usage_owner", "user_id", "created_at"),
        sa.Index("ix_usage_status", "status", "created_at"),
    )


class AuditLog(Record, Base):
    __tablename__ = "audit_logs"
    actor_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.profiles.id", ondelete="SET NULL")
    )
    action: Mapped[str]
    target_type: Mapped[str]
    target_id: Mapped[UUID | None]
    details: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    __table_args__ = (
        sa.CheckConstraint("jsonb_typeof(details) = 'object'", name="details"),
        sa.Index("ix_audit_target", "target_type", "target_id", "created_at"),
        sa.Index("ix_audit_actor", "actor_id", "created_at"),
    )
