"""Initial private academic schema. Do not import mutable application models here."""

from pathlib import Path

from alembic import op

revision = "0001_scholar"
down_revision = None
branch_labels = None
depends_on = None

# Frozen PostgreSQL DDL. Use an explicit boundary rather than parsing SQL semicolons.
DDL = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8").strip().split("\n-- next\n")
TABLES = [
    statement.split("(", 1)[0].split(".")[1].strip()
    for statement in DDL
    if statement.startswith("CREATE TABLE scholar.")
]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions")
    op.execute("REVOKE ALL ON SCHEMA scholar FROM PUBLIC, anon, authenticated, service_role")
    for statement in DDL:
        op.execute(statement.removesuffix(";"))
    for table in [*TABLES, "alembic_version"]:
        op.execute(f"ALTER TABLE scholar.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        "REVOKE ALL ON ALL TABLES IN SCHEMA scholar FROM PUBLIC, anon, authenticated, service_role"
    )
    op.execute("INSERT INTO scholar.roles (name) VALUES ('student'), ('reviewer'), ('admin')")


def downgrade() -> None:
    # Never drop Supabase extensions, the auth schema, or populated application tables.
    for table in reversed(TABLES):
        if table != "roles":
            op.execute(f"""
                DO $$ BEGIN
                    IF EXISTS (SELECT 1 FROM scholar.{table}) THEN
                        RAISE EXCEPTION 'Refusing downgrade of populated scholar schema';
                    END IF;
                END $$
            """)
        op.drop_table(table, schema="scholar")
