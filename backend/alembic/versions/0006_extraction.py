"""Lease-based extraction with a worker login and admin-only review projections."""

from pathlib import Path

from alembic import op

revision = "0006_extraction"
down_revision = "0005_storage"
branch_labels = None
depends_on = None

WORKER = (
    "claim_extraction(uuid)",
    "save_extraction(uuid,integer,jsonb)",
    "fail_extraction(uuid,integer,text)",
)
RETRY = "retry_extraction(uuid)"
VIEWS = ("admin_extraction_jobs", "admin_extracted_pages")


def upgrade() -> None:
    op.execute("CREATE ROLE scholar_worker LOGIN NOINHERIT NOCREATEDB NOCREATEROLE")
    op.execute("GRANT USAGE ON SCHEMA scholar TO scholar_worker")
    for statement in (
        Path(__file__).with_suffix(".sql").read_text(encoding="utf-8").split("\n-- next\n")
    ):
        op.execute(statement.strip().removesuffix(";"))
    for fn in (*WORKER, RETRY):
        role = "scholar_api" if fn == RETRY else "scholar_worker"
        op.execute(
            f"REVOKE ALL ON FUNCTION scholar.{fn} FROM PUBLIC,anon,authenticated,"
            "service_role,scholar_api,scholar_worker"
        )
        op.execute(f"GRANT EXECUTE ON FUNCTION scholar.{fn} TO {role}")
    for view in VIEWS:
        op.execute(
            f"REVOKE ALL ON scholar.{view} FROM PUBLIC,anon,authenticated,"
            "service_role,scholar_worker"
        )
        op.execute(f"GRANT SELECT ON scholar.{view} TO scholar_api")


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM scholar.ingestion_jobs
                       WHERE state='running' AND idempotency_key LIKE 'extract:%') THEN
                RAISE EXCEPTION 'Stop active extraction leases before downgrade';
            END IF;
        END $$""")
    for view in VIEWS:
        op.execute(f"DROP VIEW scholar.{view}")
    for fn in (*WORKER, RETRY):
        op.execute(f"DROP FUNCTION scholar.{fn}")
    op.execute("REVOKE USAGE ON SCHEMA scholar FROM scholar_worker")
    op.execute("DROP ROLE scholar_worker")
