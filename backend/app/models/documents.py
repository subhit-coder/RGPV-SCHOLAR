"""Versioned source material, page provenance, ingestion and retrieval data."""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Created, Record, Review


class Document(Record, Base):
    __tablename__ = "documents"
    kind: Mapped[str]
    title: Mapped[str]
    __table_args__ = (
        sa.CheckConstraint("kind IN ('syllabus','exam','notes')", name="kind"),
        sa.CheckConstraint("btrim(title) <> ''", name="title"),
    )


class DocumentVersion(Review, Record, Base):
    __tablename__ = "document_versions"
    document_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.documents.id"))
    revision: Mapped[int]
    source_url: Mapped[str | None]
    storage_key: Mapped[str | None] = mapped_column(unique=True)
    sha256: Mapped[str] = mapped_column(sa.String(64), unique=True)
    rights: Mapped[str]
    uploaded_by: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.profiles.id", ondelete="SET NULL")
    )
    publication_status: Mapped[str] = mapped_column(server_default="unpublished")
    published_at: Mapped[datetime | None]
    __table_args__ = (
        sa.UniqueConstraint("document_id", "revision"),
        sa.CheckConstraint("revision > 0", name="revision"),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="checksum"),
        sa.CheckConstraint("btrim(rights) <> ''", name="rights"),
        sa.CheckConstraint(
            "coalesce(btrim(source_url), '') <> '' OR coalesce(btrim(storage_key), '') <> ''",
            name="source",
        ),
        sa.CheckConstraint(
            "publication_status IN ('unpublished','published','withdrawn','superseded')",
            name="publication",
        ),
        sa.CheckConstraint(
            "publication_status <> 'published' OR (review_status = 'approved' "
            "AND reviewed_at IS NOT NULL AND published_at IS NOT NULL)",
            name="approved_before_publication",
        ),
    )


class UploadTicket(Record, Base):
    __tablename__ = "upload_tickets"
    sha256: Mapped[str] = mapped_column(sa.String(64), unique=True)
    metadata_digest: Mapped[bytes]
    byte_size: Mapped[int]
    page_count: Mapped[int]
    created_by: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.profiles.id", ondelete="SET NULL")
    )
    document_version_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.document_versions.id"), unique=True
    )
    completed_at: Mapped[datetime | None]
    __table_args__ = (
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="digest"),
        sa.CheckConstraint("byte_size BETWEEN 1 AND 6291456", name="size"),
        sa.CheckConstraint("page_count BETWEEN 1 AND 500", name="pages"),
        sa.CheckConstraint(
            "(document_version_id IS NULL) = (completed_at IS NULL)", name="completion"
        ),
    )


class DocumentPage(Base):
    __tablename__ = "document_pages"
    document_version_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.document_versions.id"), primary_key=True
    )
    page_number: Mapped[int] = mapped_column(primary_key=True)
    raw_text: Mapped[str]
    cleaned_text: Mapped[str | None]
    used_ocr: Mapped[bool] = mapped_column(server_default=sa.false())
    __table_args__ = (sa.CheckConstraint("page_number > 0", name="number"),)


class ReviewEvent(Created, Base):
    """Private review history. Corrections never replace extraction output."""

    __tablename__ = "review_events"
    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    document_version_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.document_versions.id"))
    actor_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.profiles.id", ondelete="SET NULL")
    )
    action: Mapped[str]
    page_number: Mapped[int | None]
    corrected_text: Mapped[str | None]
    note: Mapped[str | None]
    evidence_reference: Mapped[str | None]
    syllabus_version_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.syllabus_versions.id")
    )
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["document_version_id", "page_number"],
            ["scholar.document_pages.document_version_id", "scholar.document_pages.page_number"],
        ),
        sa.CheckConstraint(
            "action IN ('page','approve','reject','reopen','publish','withdraw')", name="action"
        ),
        sa.CheckConstraint("(action = 'page') = (page_number IS NOT NULL)", name="page"),
        sa.CheckConstraint(
            "corrected_text IS NULL OR (action = 'page' AND length(corrected_text) <= 200000)",
            name="correction",
        ),
        sa.CheckConstraint(
            "(action = 'approve') = (evidence_reference IS NOT NULL)", name="evidence"
        ),
        sa.CheckConstraint(
            "action NOT IN ('reject','reopen','withdraw') OR coalesce(length(btrim(note)),0) >= 8",
            name="reason",
        ),
        sa.CheckConstraint("action <> 'publish' OR syllabus_version_id IS NOT NULL", name="scope"),
        sa.Index("ix_review_version", "document_version_id", "id"),
        sa.Index("ix_review_page", "document_version_id", "page_number", "id"),
    )


class IngestionJob(Record, Base):
    __tablename__ = "ingestion_jobs"
    document_version_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.document_versions.id"), index=True
    )
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    state: Mapped[str] = mapped_column(server_default="queued")
    attempts: Mapped[int] = mapped_column(server_default="0")
    lease_until: Mapped[datetime | None]
    error_code: Mapped[str | None]
    __table_args__ = (
        sa.CheckConstraint("attempts >= 0", name="attempts"),
        sa.CheckConstraint(
            "state IN ('queued','running','review_required','indexing','completed','failed')",
            name="state",
        ),
        sa.Index("ix_ingestion_queue", "state", "lease_until", "created_at"),
    )


class DocumentChunk(Record, Base):
    __tablename__ = "document_chunks"
    document_version_id: Mapped[UUID]
    syllabus_version_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.syllabus_versions.id"))
    unit_id: Mapped[UUID | None]
    topic_id: Mapped[UUID | None]
    ordinal: Mapped[int]
    body: Mapped[str]
    page_from: Mapped[int]
    page_to: Mapped[int]
    __table_args__ = (
        sa.UniqueConstraint("document_version_id", "syllabus_version_id", "ordinal"),
        sa.ForeignKeyConstraint(
            ["unit_id", "syllabus_version_id"],
            ["scholar.units.id", "scholar.units.syllabus_version_id"],
        ),
        sa.ForeignKeyConstraint(
            ["topic_id", "unit_id"], ["scholar.topics.id", "scholar.topics.unit_id"]
        ),
        sa.CheckConstraint("topic_id IS NULL OR unit_id IS NOT NULL", name="topic_scope"),
        sa.ForeignKeyConstraint(
            ["document_version_id", "page_from"],
            ["scholar.document_pages.document_version_id", "scholar.document_pages.page_number"],
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id", "page_to"],
            ["scholar.document_pages.document_version_id", "scholar.document_pages.page_number"],
        ),
        sa.CheckConstraint(
            "page_to >= page_from AND ordinal >= 0 AND btrim(body) <> ''", name="range"
        ),
        sa.Index("ix_chunk_scope", "syllabus_version_id", "unit_id", "topic_id"),
    )


class EmbeddingModel(Record, Base):
    __tablename__ = "embedding_models"
    provider: Mapped[str]
    model_name: Mapped[str]
    revision: Mapped[str]
    dimensions: Mapped[int]
    __table_args__ = (
        sa.UniqueConstraint("provider", "model_name", "revision", "dimensions"),
        sa.UniqueConstraint("id", "dimensions"),
        sa.CheckConstraint("dimensions BETWEEN 1 AND 16000", name="dimensions"),
    )


class Embedding(Created, Base):
    __tablename__ = "embeddings"
    chunk_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.document_chunks.id", ondelete="CASCADE"), primary_key=True
    )
    model_id: Mapped[UUID] = mapped_column(primary_key=True)
    dimensions: Mapped[int]
    embedding: Mapped[list[float]] = mapped_column(Vector())
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["model_id", "dimensions"],
            ["scholar.embedding_models.id", "scholar.embedding_models.dimensions"],
        ),
        sa.CheckConstraint("extensions.vector_dims(embedding) = dimensions", name="dimensions"),
        sa.Index("ix_embeddings_model", "model_id", "dimensions"),
    )


class IndexPlan(Created, Base):
    """One current indexing request per document and syllabus pair."""

    __tablename__ = "index_plans"
    job_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.ingestion_jobs.id"), primary_key=True
    )
    syllabus_version_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.syllabus_versions.id"))
    model_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.embedding_models.id"))
    requested_by: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("scholar.profiles.id", ondelete="SET NULL")
    )
    generation: Mapped[UUID] = mapped_column(server_default=sa.func.gen_random_uuid())
    base_attempt: Mapped[int] = mapped_column(server_default="0")
    signature: Mapped[str]
    sections: Mapped[list[dict]] = mapped_column(JSONB)
    __table_args__ = (
        sa.CheckConstraint("base_attempt >= 0", name="attempt"),
        sa.CheckConstraint(
            "jsonb_typeof(sections) = 'array' AND jsonb_array_length(sections) BETWEEN 1 AND 500",
            name="sections",
        ),
        sa.Index("ix_index_scope", "syllabus_version_id", "model_id"),
    )


class ChunkSpan(Base):
    """Offsets are Unicode code points within the reviewed page. End is exclusive."""

    __tablename__ = "chunk_spans"
    chunk_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("scholar.document_chunks.id", ondelete="CASCADE"), primary_key=True
    )
    job_id: Mapped[UUID] = mapped_column(sa.ForeignKey("scholar.index_plans.job_id"), index=True)
    generation: Mapped[UUID]
    section_number: Mapped[int]
    start_char: Mapped[int]
    end_char: Mapped[int]
    tokens: Mapped[int]
    __table_args__ = (
        sa.CheckConstraint(
            "section_number >= 0 AND start_char >= 0 AND end_char > start_char", name="range"
        ),
        sa.CheckConstraint("tokens BETWEEN 1 AND 512", name="tokens"),
    )
