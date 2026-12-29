"""Verified previous examinations and staff-reviewed question groups."""

from pathlib import Path

from alembic import op

revision = "0011_pyq"
down_revision = "0010_answers"
branch_labels = None
depends_on = None

VIEWS = ("pyq_questions", "review_pyq_families")
REVIEW = "review_pyq_family(uuid,bigint,uuid,text,uuid[],boolean)"
EXAM = "record_verified_exam(uuid,uuid,uuid,jsonb)"
ROLES = "PUBLIC,anon,authenticated,service_role,scholar_api,scholar_worker"


def upgrade() -> None:
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    for part in sql.split("\n-- next\n"):
        op.execute(part.strip().removesuffix(";"))
    for view in VIEWS:
        op.execute(f"REVOKE ALL ON scholar.{view} FROM {ROLES}")
        op.execute(f"GRANT SELECT ON scholar.{view} TO scholar_api")
    for command in (REVIEW, EXAM):
        op.execute(f"REVOKE ALL ON FUNCTION scholar.{command} FROM {ROLES}")
    op.execute(f"GRANT EXECUTE ON FUNCTION scholar.{REVIEW} TO scholar_api")


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM scholar.exam_papers WHERE exam_year IS NOT NULL) THEN
                RAISE EXCEPTION 'Refusing downgrade of populated exam years';
            END IF;
        END $$""")
    op.execute(f"DROP FUNCTION scholar.{REVIEW}")
    for view in VIEWS:
        op.execute(f"DROP VIEW scholar.{view}")
    op.execute(f"DROP FUNCTION scholar.{EXAM}")
    op.execute(
        "ALTER FUNCTION scholar.record_exam_v7(uuid,uuid,uuid,jsonb) RENAME TO record_verified_exam"
    )
    op.execute("DROP VIEW scholar.review_questions")
    previous = Path(__file__).with_name("0007_review.sql").read_text(encoding="utf-8")
    view_sql = next(
        part
        for part in previous.split("\n-- next\n")
        if "CREATE VIEW scholar.review_questions " in part
    )
    op.execute(view_sql.strip().removesuffix(";"))
    op.execute(f"REVOKE ALL ON scholar.review_questions FROM {ROLES}")
    op.execute("GRANT SELECT ON scholar.review_questions TO scholar_api")
    op.execute("ALTER TABLE scholar.exam_papers DROP COLUMN exam_year")
