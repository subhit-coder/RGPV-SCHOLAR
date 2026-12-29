"""Expose only current, published passages to authenticated application requests."""

from pathlib import Path

from alembic import op

revision = "0009_retrieval"
down_revision = "0008_indexing"
branch_labels = None
depends_on = None

SEARCH = (
    "scholar.retrieve_chunks(uuid,integer,uuid,uuid,uuid,uuid,text,integer,"
    "jsonb,text,uuid,integer,integer)"
)


def upgrade() -> None:
    op.execute(
        Path(__file__).with_suffix(".sql").read_text(encoding="utf-8").strip().removesuffix(";")
    )
    op.execute(
        f"REVOKE ALL ON FUNCTION {SEARCH} FROM PUBLIC,anon,authenticated,"
        "service_role,scholar_worker,scholar_api"
    )
    op.execute(f"GRANT EXECUTE ON FUNCTION {SEARCH} TO scholar_api")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION {SEARCH}")
