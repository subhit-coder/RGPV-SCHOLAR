"""Private conversation revisions, ordered turns and scoped commands."""

from pathlib import Path

from alembic import op

revision = "0012_chat"
down_revision = "0011_pyq"
branch_labels = None
depends_on = None

FUNCTIONS = (
    "chat_quote_visible(uuid)",
    "write_chat(text,uuid,bigint,uuid,text,uuid,text,text,jsonb,jsonb,jsonb)",
)


def upgrade() -> None:
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    for part in sql.split("\n-- next\n"):
        op.execute(part.strip().removesuffix(";"))
    for fn in FUNCTIONS:
        op.execute(
            f"REVOKE ALL ON FUNCTION scholar.{fn} FROM "
            "PUBLIC,anon,authenticated,service_role,scholar_worker,scholar_api"
        )
        op.execute(f"GRANT EXECUTE ON FUNCTION scholar.{fn} TO scholar_api")


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM scholar.conversations WHERE revision<>0)
               OR EXISTS (SELECT 1 FROM scholar.messages WHERE turn_revision IS NOT NULL)
            THEN RAISE EXCEPTION 'Refusing downgrade of active conversation history';
            END IF;
        END $$""")
    for fn in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION scholar.{fn}")
    op.execute("ALTER TABLE scholar.messages DROP COLUMN turn_revision, DROP COLUMN details")
    op.execute("ALTER TABLE scholar.conversations DROP COLUMN revision")
