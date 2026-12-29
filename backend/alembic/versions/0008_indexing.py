"""Admin-selected approved sections and a fenced local vector worker."""

from pathlib import Path

from alembic import op

revision = "0008_indexing"
down_revision = "0007_review"
branch_labels = None
depends_on = None

VIEWS = ("admin_index_jobs", "admin_index_chunks")
API = "request_index(uuid,uuid,bigint,text,jsonb,uuid)"
WORKER = (
    "claim_index(uuid)",
    "save_index(uuid,integer,jsonb,integer)",
    "fail_index(uuid,integer,text)",
)
INTERNAL = ("index_signature(uuid,uuid,jsonb)", "index_sections(uuid,jsonb)")


def upgrade() -> None:
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    for item in sql.split("\n-- next\n"):
        op.execute(item.strip().removesuffix(";"))
    for fn in (*WORKER, API, *INTERNAL):
        op.execute(
            f"REVOKE ALL ON FUNCTION scholar.{fn} FROM PUBLIC,anon,authenticated,"
            "service_role,scholar_api,scholar_worker"
        )
        if fn not in INTERNAL:
            role = "scholar_api" if fn == API else "scholar_worker"
            op.execute(f"GRANT EXECUTE ON FUNCTION scholar.{fn} TO {role}")
    for view in VIEWS:
        op.execute(
            f"REVOKE ALL ON scholar.{view} FROM PUBLIC,anon,authenticated,"
            "service_role,scholar_worker,scholar_api"
        )
        op.execute(f"GRANT SELECT ON scholar.{view} TO scholar_api")


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
           IF EXISTS (SELECT 1 FROM scholar.index_plans) THEN
               RAISE EXCEPTION 'Refusing downgrade of populated indexing plans';
           END IF;
        END $$""")
    for fn in (API, *WORKER, *INTERNAL):
        op.execute(f"DROP FUNCTION scholar.{fn}")
    for view in VIEWS:
        op.execute(f"DROP VIEW scholar.{view}")
    op.execute("DROP TABLE scholar.chunk_spans")
    op.execute("DROP TABLE scholar.index_plans")
