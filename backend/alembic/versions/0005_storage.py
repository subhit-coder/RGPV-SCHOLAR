"""Private upload reservations and admin-only document registration."""

from pathlib import Path

from alembic import op

revision = "0005_storage"
down_revision = "0004_admin"
branch_labels = None
depends_on = None

FUNCTIONS = ("reserve_pdf(text,integer,integer,jsonb)", "complete_pdf(uuid,jsonb)")
VIEWS = ("admin_uploads", "admin_documents")


def upgrade() -> None:
    for statement in (
        Path(__file__).with_suffix(".sql").read_text(encoding="utf-8").split("\n-- next\n")
    ):
        op.execute(statement.strip().removesuffix(";"))
    for fn in FUNCTIONS:
        op.execute(
            f"REVOKE ALL ON FUNCTION scholar.{fn} FROM PUBLIC, anon, authenticated, service_role"
        )
        op.execute(f"GRANT EXECUTE ON FUNCTION scholar.{fn} TO scholar_api")
    for view in VIEWS:
        op.execute(f"REVOKE ALL ON scholar.{view} FROM PUBLIC, anon, authenticated, service_role")
        op.execute(f"GRANT SELECT ON scholar.{view} TO scholar_api")


def downgrade() -> None:
    op.execute("""
      DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM scholar.upload_tickets) THEN
            RAISE EXCEPTION 'Refusing downgrade of populated upload tickets';
        END IF;
      END $$""")
    for view in VIEWS:
        op.execute(f"DROP VIEW scholar.{view}")
    for fn in FUNCTIONS:
        op.execute(f"DROP FUNCTION scholar.{fn}")
    op.drop_table("upload_tickets", schema="scholar")
