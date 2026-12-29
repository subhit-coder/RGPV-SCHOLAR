"""Offline schema and migration checks, with no emulated database."""

from io import StringIO
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

from app.db.migrate import REVISION
from app.models import Base

BACKEND = Path(__file__).resolve().parents[1]


def migration_config(output: StringIO) -> Config:
    return Config(str(BACKEND / "alembic.ini"), output_buffer=output)


def test_model_scope_and_auth_reference() -> None:
    configure_mappers()
    tables = Base.metadata.sorted_tables
    assert len(tables) == 31
    assert all(t.schema == "scholar" and len(t.primary_key.columns) for t in tables)
    links = [
        fk.target_fullname
        for t in tables
        for fk in t.foreign_keys
        if fk.column.table.schema != "scholar"
    ]
    assert links == ["auth.users.id"]


def test_baseline_matches_postgresql_model_ddl() -> None:
    # Keep the initial snapshot immutable. Compare later revisions to migrated PostgreSQL.
    statements = []
    for table in Base.metadata.sorted_tables:
        if table.name in {
            "upload_tickets",
            "review_events",
            "index_plans",
            "chunk_spans",
            "upload_authorization",
        }:
            continue  # Verified against the corresponding later revision.
        ddl = CreateTable(table)
        later = {
            "exam_papers": {"exam_year"},
            "conversations": {"revision"},
            "messages": {"turn_revision", "details"},
        }
        ddl.columns = [c for c in ddl.columns if c.element.name not in later.get(table.name, ())]
        statements.append(ddl)
        statements.extend(
            CreateIndex(i)
            for i in sorted(table.indexes, key=lambda i: i.name)
            if i.name != "ix_message_turn"
        )
    actual = (BACKEND / "alembic/versions/0001_scholar.sql").read_text(encoding="utf-8")
    frozen = actual.strip().split("\n-- next\n")
    assert len(frozen) == len(statements)
    for ddl, stored in zip(statements, frozen, strict=True):
        sql = str(ddl.compile(dialect=dialect())).replace(
            "embedding VECTOR ", "embedding extensions.vector "
        )
        if "CREATE TABLE scholar.roles" in sql:
            sql = sql.replace(
                "name IN ('student','reviewer','admin','uploader')",
                "name IN ('student','reviewer','admin')",
            )
        assert sql.split() == stored.removesuffix(";").split()


def test_upgrade_renders_without_credentials() -> None:
    output = StringIO()
    config = migration_config(output)
    assert ScriptDirectory.from_config(config).get_heads() == [REVISION]
    command.upgrade(config, "head", sql=True)
    sql = output.getvalue()
    assert sql.strip().startswith("BEGIN;")
    assert sql.strip().endswith("COMMIT;")
    assert "CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions" in sql
    assert sql.count("CREATE TABLE scholar.") == 32
    assert sql.count("ENABLE ROW LEVEL SECURITY") == 32
    assert "REVOKE ALL ON SCHEMA scholar" in sql
    assert "REFERENCES auth.users" in sql
    assert "CREATE TABLE auth." not in sql
    assert "DROP " not in sql.replace("DROP CONSTRAINT ck_roles_role", "")
    assert "extensions.vector_dims(embedding) = dimensions" in sql
    assert "INSERT INTO scholar.roles" in sql
    # Catalog inserts are allowed only inside the role-checked admin command.
    before, command_body = sql.split("CREATE FUNCTION scholar.write_catalog(", 1)
    _, after = command_body.split("$body$;", 1)
    assert "INSERT INTO scholar.branches" not in before + after
    assert sql.count("CREATE POLICY") == 6
    assert "CREATE ROLE scholar_api LOGIN NOINHERIT" in sql
    assert "GRANT SELECT ON scholar.user_roles TO scholar_api" in sql
    assert "GRANT INSERT" not in sql
    assert "GRANT UPDATE(display_name, language)" in sql
    assert "SECURITY DEFINER SET search_path = ''" in sql
    assert "ALTER TABLE auth." not in sql
    assert "PASSWORD" not in sql


def test_downgrade_does_not_drop_external_objects() -> None:
    output = StringIO()
    command.downgrade(migration_config(output), f"{REVISION}:base", sql=True)
    sql = output.getvalue()
    assert "Refusing downgrade of populated" in sql
    assert "DROP EXTENSION" not in sql
    assert "DROP SCHEMA" not in sql
    assert "CASCADE" not in sql
    assert "DROP TABLE auth." not in sql


def test_catalog_upgrade_exposes_only_narrow_views() -> None:
    output = StringIO()
    command.upgrade(migration_config(output), "0002_auth:0003_catalog", sql=True)
    sql = output.getvalue()
    assert sql.count("security_barrier = true") == 2
    assert sql.count("GRANT SELECT ON scholar.catalog_") == 2
    assert "scholar.session_owner()" in sql
    assert "dv.review_status = 'approved'" in sql
    assert "dv.publication_status = 'published'" in sql
    assert "v.status = 'published'" in sql and "d.kind = 'syllabus'" in sql
    for field in ("storage_key", "source_url", "raw_text", "sha256", "PASSWORD", "INSERT INTO"):
        assert field not in sql


def test_storage_ddl_matches_orm_and_leaves_provider_tables_untouched() -> None:
    output = StringIO()
    command.upgrade(migration_config(output), "0004_admin:0005_storage", sql=True)
    sql = output.getvalue()
    table = Base.metadata.tables["scholar.upload_tickets"]
    expected = str(CreateTable(table).compile(dialect=dialect()))
    assert " ".join(expected.split()) in " ".join(sql.split())
    assert "FROM storage.objects" in sql
    assert "GRANT SELECT ON scholar.admin_documents" in sql
    assert sql.count("REVOKE ALL ON FUNCTION") == 2
    for command_text in (
        "UPDATE storage.",
        "DELETE FROM storage.",
        "INSERT INTO storage.",
        "ALTER TABLE storage.",
        "GRANT INSERT",
    ):
        assert command_text not in sql


def test_extraction_grants_and_lease_guards() -> None:
    output = StringIO()
    command.upgrade(migration_config(output), "0005_storage:0006_extraction", sql=True)
    sql = output.getvalue()
    assert "CREATE ROLE scholar_worker LOGIN NOINHERIT" in sql
    assert sql.count("SECURITY DEFINER SET search_path = ''") == 4
    assert sql.count("REVOKE ALL ON FUNCTION") == 4
    assert sql.count("security_barrier=true") == 2
    assert "GRANT EXECUTE ON FUNCTION scholar.retry_extraction(uuid) TO scholar_api" in sql
    assert "FOR UPDATE OF j SKIP LOCKED" in sql
    assert "j.lease_until>clock_timestamp()" in sql
    assert "j.attempts=attempt" in sql
    assert "GRANT SELECT ON scholar.document_pages" not in sql
    assert "UPDATE scholar.document_versions" not in sql
    assert "UPDATE scholar.document_pages" not in sql


def test_review_table_and_grants():
    output = StringIO()
    command.upgrade(migration_config(output), "0006_extraction:0007_review", sql=True)
    sql = output.getvalue()
    table = Base.metadata.tables["scholar.review_events"]
    for element in (CreateTable(table), *(CreateIndex(idx) for idx in table.indexes)):
        expected = str(element.compile(dialect=dialect()))
        assert " ".join(expected.split()) in " ".join(sql.split())
    assert sql.count("security_barrier=true") == 5
    assert "ALTER TABLE scholar.review_events ENABLE ROW LEVEL SECURITY" in sql
    assert "GRANT EXECUTE ON FUNCTION scholar.record_verified_exam" not in sql
    assert "GRANT SELECT ON scholar.review_events" not in sql
    assert "UPDATE scholar.document_pages" not in sql
    assert "UPDATE scholar.user_roles" not in sql
    assert "source.review_revision<>expected" in sql
    assert "scope_verified" in sql and "rights_verified" in sql
    assert "outline_token" in sql and "u.syllabus_version_id=scope_id" in sql


def test_indexing_shape_and_grants():
    from app.indexing.assets import MODEL
    from app.indexing.assets import REVISION as model_revision

    output = StringIO()
    command.upgrade(migration_config(output), "0007_review:0008_indexing", sql=True)
    sql = output.getvalue()
    for name in ("index_plans", "chunk_spans"):
        table = Base.metadata.tables["scholar." + name]
        for ddl in (CreateTable(table), *(CreateIndex(idx) for idx in table.indexes)):
            expected = str(ddl.compile(dialect=dialect()))
            assert " ".join(expected.split()) in " ".join(sql.split())
    assert MODEL in sql and model_revision in sql
    assert sql.count("REVOKE ALL ON FUNCTION") == 6
    assert sql.count("security_barrier=true") == 2
    assert sql.count("ENABLE ROW LEVEL SECURITY") == 2
    assert "GRANT EXECUTE ON FUNCTION scholar.index_sections" not in sql
    assert "GRANT EXECUTE ON FUNCTION scholar.index_signature" not in sql
    assert "WHERE h.job_id=work_id AND h.chunk_id=c.id" in sql
    assert "FOR UPDATE OF j SKIP LOCKED" in sql
    assert "j.attempts=attempt" in sql
    assert "extensions.vector_norm(vec)" in sql
    assert "UPDATE scholar.document_pages" not in sql


def test_retrieval_permissions_and_compatibility():
    from app.indexing import assets

    output = StringIO()
    command.upgrade(migration_config(output), "0008_indexing:0009_retrieval", sql=True)
    sql = output.getvalue()
    assert sql.count("GRANT EXECUTE ON FUNCTION scholar.retrieve_chunks") == 1
    assert "TO scholar_api" in sql and "GRANT SELECT" not in sql
    assert "FROM PUBLIC,anon,authenticated,service_role,scholar_worker,scholar_api" in sql
    assert "SECURITY DEFINER SET search_path=''" in sql
    assert all(x in sql for x in (assets.MODEL, assets.PROVIDER, assets.REVISION))
    assert f"e.dimensions={assets.DIM}" in sql
    assert "h.generation=p.generation" in sql and "scholar.index_signature" in sql
    assert "scholar.catalog_outline" in sql and "v.publication_status='published'" in sql
    assert "OPERATOR(extensions.<=>)" in sql and "score>=0.80" in sql
    assert "INSERT INTO scholar.usage_logs" in sql
    assert "CREATE TABLE" not in sql and "storage_key" not in sql


def test_answer_function_has_narrow_grants_and_current_evidence():
    from app.rag import assets
    from app.rag.model import MAX_INPUT, MAX_OUTPUT

    output = StringIO()
    command.upgrade(migration_config(output), "0009_retrieval:0010_answers", sql=True)
    sql = output.getvalue()
    assert "GRANT SELECT" not in sql and "CREATE TABLE" not in sql
    assert "REVOKE ALL ON FUNCTION scholar.finish_answer" in sql
    assert "FROM PUBLIC,anon,authenticated,service_role,scholar_api,scholar_worker" in sql
    assert sql.count("GRANT EXECUTE ON FUNCTION scholar.finish_answer") == 1
    assert "TO scholar_api" in sql
    assert "SECURITY DEFINER SET search_path=''" in sql and "scholar.session_owner()" in sql
    assert "l.user_id=actor" in sql and "l.request_id=search_id" in sql
    assert "scholar.catalog_outline" in sql and "v.publication_status='published'" in sql
    assert "p.generation=h.generation" in sql and "p.signature=scholar.index_signature" in sql
    assert "f.body_hash=" in sql and "f.title_hash=" in sql and "'source_changed'" in sql
    assert assets.MODEL in sql
    assert f"BETWEEN 0 AND {MAX_INPUT}" in sql and f"BETWEEN 0 AND {MAX_OUTPUT}" in sql
    assert sql.count("INSERT INTO scholar.usage_logs") == 1
    assert "storage_key" not in sql and "INSERT INTO scholar.messages" not in sql


def test_pyq_upgrade_only_exposes_verified_views_and_review_command():
    output = StringIO()
    command.upgrade(migration_config(output), "0010_answers:0011_pyq", sql=True)
    sql = output.getvalue()
    table = Base.metadata.tables["scholar.exam_papers"]
    assert table.c.exam_year.nullable
    assert "ADD COLUMN exam_year integer" in sql and "ck_exam_papers_year" in sql
    assert "PERFORM scholar.record_exam_v7" in sql
    assert "GRANT EXECUTE ON FUNCTION scholar.record_verified_exam" not in sql
    assert "GRANT EXECUTE ON FUNCTION scholar.record_exam_v7" not in sql
    assert sql.count("GRANT EXECUTE ON FUNCTION") == 1
    assert "GRANT EXECUTE ON FUNCTION scholar.review_pyq_family" in sql
    assert "GRANT SELECT ON scholar.pyq_questions TO scholar_api" in sql
    assert "GRANT SELECT ON scholar.exam_" not in sql
    assert "CREATE VIEW scholar.review_pyq_families WITH (security_barrier=true)" in sql
    view = sql.split("CREATE VIEW scholar.pyq_questions ", 1)[1].split(
        "CREATE VIEW scholar.review_pyq_families", 1
    )[0]
    assert "WITH (security_barrier=true)" in view and "scholar.catalog_versions" in view
    assert "v.publication_status='published'" in view and "a.syllabus_version_id=scope.id" in view
    assert "q.approved_text AS question_text" in view and "q.raw_text" not in view
    for name in ("p", "q", "m", "f", "link"):
        assert f"{name}.review_status='approved'" in view
    assert "sittings<2" in sql and "pg_advisory_xact_lock" in sql
    assert "INSERT INTO scholar.audit_logs" in sql and "UPDATE scholar.document_pages" not in sql


def test_owner_checked_chat_writes_and_migration():
    output = StringIO()
    command.upgrade(migration_config(output), "0011_pyq:0012_chat", sql=True)
    sql = output.getvalue()
    assert sql.count("GRANT EXECUTE ON FUNCTION") == 2
    assert "GRANT INSERT" not in sql and "GRANT UPDATE" not in sql and "GRANT DELETE" not in sql
    assert "CREATE UNIQUE INDEX ix_message_turn" in sql
    assert "chat.user_id=scholar.session_owner()" in sql
    assert "WHERE c.id=target AND c.user_id=actor FOR UPDATE" in sql
    assert "expected IS DISTINCT FROM chat.revision" in sql
    assert sql.count("INSERT INTO scholar.messages") == 2
    assert "scholar.chat_quote_visible(assistant_id)" in sql
    assert "ALTER TABLE auth." not in sql
    down = StringIO()
    command.downgrade(migration_config(down), "0012_chat:0011_pyq", sql=True)
    assert "Refusing downgrade of active conversation history" in down.getvalue()


def test_uploader_ddl_only_changes_intake() -> None:
    output = StringIO()
    command.upgrade(migration_config(output), "0012_chat:0013_uploader", sql=True)
    sql = output.getvalue()
    assert "VALUES ('uploader')" in sql
    assert sql.count("ticket.created_by IS DISTINCT FROM actor") == 2
    assert sql.count("IF actor IS NULL OR meta->>'document_id' IS NOT NULL") == 2
    assert "CHECK (singleton)" in sql and "lower(u.email)=b.email" in sql
    assert "r.role IN ('admin','reviewer')" in sql
    assert "GRANT SELECT ON scholar.upload_receipts TO scholar_api" in sql
    assert "v.uploaded_by=t.created_by" in sql
    assert "GRANT INSERT" not in sql
    assert "CREATE OR REPLACE FUNCTION scholar.write_catalog" not in sql
    assert "CREATE OR REPLACE FUNCTION scholar.publish" not in sql
