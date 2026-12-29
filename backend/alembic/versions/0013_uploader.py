"""Add a file-intake-only role without expanding any review, download or publish grants."""

from pathlib import Path

from alembic import op

revision = "0013_uploader"
down_revision = "0012_chat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE scholar.roles DROP CONSTRAINT ck_roles_role")
    op.execute("""ALTER TABLE scholar.roles ADD CONSTRAINT ck_roles_role
                  CHECK (name IN ('student','reviewer','admin','uploader'))""")
    op.execute("INSERT INTO scholar.roles(name) VALUES ('uploader')")
    for sql in Path(__file__).with_suffix(".sql").read_text(encoding="utf-8").split("\n-- next\n"):
        op.execute(sql.strip().removesuffix(";"))
    op.execute("""REVOKE ALL ON scholar.upload_receipts
                  FROM PUBLIC, anon, authenticated, service_role, scholar_worker, scholar_api""")
    op.execute("GRANT SELECT ON scholar.upload_receipts TO scholar_api")


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM scholar.user_roles WHERE role='uploader')
             OR EXISTS (SELECT 1 FROM scholar.upload_authorization) THEN
            RAISE EXCEPTION 'Remove uploader assignments before downgrading';
          END IF;
        END $$""")
    op.execute("DROP VIEW scholar.upload_receipts")
    prior = Path(__file__).with_name("0005_storage.sql").read_text(encoding="utf-8")
    for sql in prior.split("\n-- next\n"):
        statement = sql.strip()
        if statement.startswith(
            ("CREATE FUNCTION scholar.reserve_pdf(", "CREATE FUNCTION scholar.complete_pdf(")
        ):
            op.execute(statement.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    op.execute("DROP FUNCTION scholar.upload_owner()")
    op.execute("DROP TABLE scholar.upload_authorization")
    op.execute("DELETE FROM scholar.roles WHERE name='uploader'")
    op.execute("ALTER TABLE scholar.roles DROP CONSTRAINT ck_roles_role")
    op.execute("""ALTER TABLE scholar.roles ADD CONSTRAINT ck_roles_role
                  CHECK (name IN ('student','reviewer','admin'))""")
