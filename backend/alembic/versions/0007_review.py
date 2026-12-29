"""Private page verification, scoped academic approval and admin publication."""

from pathlib import Path

from alembic import op

revision = "0007_review"
down_revision = "0006_extraction"
branch_labels = None
depends_on = None

VIEWS = (
    "review_documents",
    "review_pages",
    "review_history",
    "review_questions",
    "admin_publication_preview",
)
COMMAND = "review_document(uuid,bigint,text,jsonb)"
INTERNAL = "record_verified_exam(uuid,uuid,uuid,jsonb)"
CHECK = "can_review()"


def upgrade() -> None:
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    for statement in sql.split("\n-- next\n"):
        op.execute(statement.strip().removesuffix(";"))
    for fn in (INTERNAL, CHECK, COMMAND):
        op.execute(
            f"REVOKE ALL ON FUNCTION scholar.{fn} FROM PUBLIC,anon,authenticated,"
            "service_role,scholar_api,scholar_worker"
        )
        if fn != INTERNAL:
            op.execute(f"GRANT EXECUTE ON FUNCTION scholar.{fn} TO scholar_api")
    for view in VIEWS:
        op.execute(
            f"REVOKE ALL ON scholar.{view} FROM PUBLIC,anon,authenticated,"
            "service_role,scholar_worker,scholar_api"
        )
        op.execute(f"GRANT SELECT ON scholar.{view} TO scholar_api")


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM scholar.review_events) THEN
            RAISE EXCEPTION 'Refusing downgrade of populated review history';
          END IF;
        END $$""")
    op.execute(f"DROP FUNCTION scholar.{COMMAND}")
    op.execute(f"DROP FUNCTION scholar.{INTERNAL}")
    for view in reversed(VIEWS):
        op.execute(f"DROP VIEW scholar.{view}")
    op.execute(f"DROP FUNCTION scholar.{CHECK}")
    op.execute("DROP TABLE scholar.review_events")
