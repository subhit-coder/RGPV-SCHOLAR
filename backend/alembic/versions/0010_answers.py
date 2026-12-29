"""Revalidate evidence and meter a local answer attempt in one transaction."""

from pathlib import Path

from alembic import op

revision = "0010_answers"
down_revision = "0009_retrieval"
branch_labels = None
depends_on = None

FINISH = (
    "scholar.finish_answer(uuid,uuid,uuid,integer,uuid,uuid,uuid,uuid,text,"
    "jsonb,text,text,integer,integer,integer)"
)


def upgrade() -> None:
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    op.execute(sql.strip().removesuffix(";"))
    op.execute(
        f"REVOKE ALL ON FUNCTION {FINISH} FROM PUBLIC,anon,authenticated,"
        "service_role,scholar_api,scholar_worker"
    )
    op.execute(f"GRANT EXECUTE ON FUNCTION {FINISH} TO scholar_api")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION {FINISH}")
