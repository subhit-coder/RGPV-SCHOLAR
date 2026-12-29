"""Opt-in development verification. Synthetic writes always run inside a rolled-back transaction."""

import os
from uuid import uuid4

import pytest
import sqlalchemy as sa

from app.core.config import Settings
from app.db.migrate import verify_schema
from app.db.session import build_engine
from app.models import Base
from app.models.catalog import Branch, Semester, Subject, SyllabusVersion
from app.models.documents import (
    Document,
    DocumentChunk,
    DocumentPage,
    DocumentVersion,
    Embedding,
    EmbeddingModel,
)

pytestmark = [
    pytest.mark.cloud,
    pytest.mark.skipif(
        os.getenv("RGPV_RUN_SCHEMA_TESTS") != "1", reason="Schema tests require opt-in"
    ),
]


@pytest.fixture(scope="module")
def engine():
    settings = Settings(_env_file=None)
    if settings.app_env != "development":
        pytest.fail("Schema checks require development settings")
    pool = build_engine(settings)
    assert pool is not None
    try:
        yield pool
    finally:
        pool.dispose()


def test_committed_schema(engine: sa.Engine) -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        verify_schema(conn)
        rows = conn.execute(
            sa.text("""
            SELECT t.relname, a.attname, a.attnotnull
              FROM pg_class t JOIN pg_attribute a ON a.attrelid = t.oid
             WHERE t.relnamespace = 'scholar'::regnamespace AND t.relkind = 'r'
               AND a.attnum > 0 AND NOT a.attisdropped AND t.relname <> 'alembic_version'
        """)
        )
        actual = {tuple(row) for row in rows}
        expected = {
            (table.name, column.name, not column.nullable)
            for table in Base.metadata.tables.values()
            for column in table.columns
        }
        assert actual == expected
        print(f"{len(actual)} column names and nullability flags match the ORM.")
        assert (
            conn.scalar(
                sa.text("""
            SELECT count(*) FROM pg_constraint WHERE connamespace='scholar'::regnamespace
             AND NOT convalidated
        """)
            )
            == 0
        )


def test_embedding_and_source_integrity(engine: sa.Engine) -> None:
    # Start an explicit transaction, never commit it, then check cleanup outside it.
    marker = uuid4()
    label = f"TEST-{marker.hex}"
    with engine.connect() as conn:
        with_rollback = conn.begin()
        try:

            def add(model, **fields):
                return conn.scalar(sa.insert(model).values(**fields).returning(model.id))

            branch = add(Branch, id=marker, code=label, name="Synthetic test branch")
            subject = add(Subject, code=label, name="Synthetic test subject")
            semester = conn.scalar(sa.select(Semester.id).where(Semester.number == 1))
            if semester is None:
                semester = add(Semester, number=1)
            syllabus = add(
                SyllabusVersion,
                branch_id=branch,
                subject_id=subject,
                semester_id=semester,
                scheme=label,
            )
            source = add(Document, kind="notes", title="Synthetic test document")
            revision = add(
                DocumentVersion,
                document_id=source,
                revision=1,
                storage_key=label,
                sha256=marker.hex * 2,
                rights="Synthetic test only",
            )
            conn.execute(
                sa.insert(DocumentPage).values(
                    document_version_id=revision, page_number=1, raw_text=label
                )
            )
            chunk = add(
                DocumentChunk,
                document_version_id=revision,
                syllabus_version_id=syllabus,
                ordinal=0,
                body=label,
                page_from=1,
                page_to=1,
            )
            model_id = add(
                EmbeddingModel,
                provider="synthetic",
                model_name=label,
                revision="test",
                dimensions=3,
            )
            vector = sa.insert(Embedding).values(chunk_id=chunk, model_id=model_id, dimensions=3)
            with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
                conn.execute(vector.values(embedding=[1.0, 0.0]))
            assert error.value.orig.sqlstate == "23514"
            conn.execute(vector.values(embedding=[1.0, 0.0, 0.0]))
            row = conn.execute(
                sa.select(
                    Embedding.embedding, Embedding.embedding.cosine_distance([0.0, 1.0, 0.0])
                ).where(Embedding.chunk_id == chunk)
            ).one()
            assert list(row[0]) == [1.0, 0.0, 0.0]
            assert row[1] == pytest.approx(1.0)
            with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
                conn.execute(
                    sa.update(DocumentVersion)
                    .where(DocumentVersion.id == revision)
                    .values(publication_status="published", published_at=sa.func.now())
                )
            assert error.value.orig.sqlstate == "23514"
        finally:
            with_rollback.rollback()
        assert conn.scalar(sa.select(Branch.id).where(Branch.id == marker)) is None
        assert conn.scalar(sa.select(Embedding.chunk_id).where(Embedding.chunk_id == chunk)) is None
        print("Vector round trip, dimension guard, publication guard and rollback passed.")
