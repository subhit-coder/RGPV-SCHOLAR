"""Read-only published catalog for verified sessions. No raw table grants."""

from alembic import op

revision = "0003_catalog"
down_revision = "0002_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Owner-rights views intentionally expose a projection. Do not rely on the owner's RLS.
    op.execute("""
        CREATE VIEW scholar.catalog_versions WITH (security_barrier = true) AS
        SELECT v.id, v.scheme, v.effective_from,
               b.id AS branch_id, b.code AS branch_code, b.name AS branch_name,
               s.number AS semester,
               c.id AS subject_id, c.code AS subject_code, c.name AS subject_name,
               dv.id AS document_version_id, dv.revision, d.title AS source_title
        FROM scholar.syllabus_versions v
        JOIN scholar.branches b ON b.id = v.branch_id
        JOIN scholar.semesters s ON s.id = v.semester_id
        JOIN scholar.subjects c ON c.id = v.subject_id
        JOIN scholar.document_versions dv ON dv.id = v.document_version_id
        JOIN scholar.documents d ON d.id = dv.document_id
        WHERE v.status = 'published'
          AND (v.effective_from IS NULL OR v.effective_from <= CURRENT_DATE)
          AND d.kind = 'syllabus'
          AND dv.review_status = 'approved' AND dv.reviewed_by IS NOT NULL
          AND dv.reviewed_at IS NOT NULL AND dv.reviewed_at <= CURRENT_TIMESTAMP
          AND dv.publication_status = 'published' AND dv.published_at <= CURRENT_TIMESTAMP
          AND EXISTS (SELECT 1 FROM scholar.user_roles r
                      WHERE r.user_id = (SELECT scholar.session_owner()))
    """)
    op.execute("""
        CREATE VIEW scholar.catalog_outline WITH (security_barrier = true) AS
        SELECT v.*, u.id AS unit_id, u.number AS unit_number, u.title AS unit_title,
               t.id AS topic_id, t.position AS topic_position, t.title AS topic_title
        FROM scholar.catalog_versions v
        LEFT JOIN scholar.units u ON u.syllabus_version_id = v.id
        LEFT JOIN scholar.topics t ON t.unit_id = u.id
    """)
    for view in ("catalog_versions", "catalog_outline"):
        op.execute(f"REVOKE ALL ON scholar.{view} FROM PUBLIC, anon, authenticated, service_role")
        op.execute(f"GRANT SELECT ON scholar.{view} TO scholar_api")


def downgrade() -> None:
    op.execute("DROP VIEW scholar.catalog_outline")
    op.execute("DROP VIEW scholar.catalog_versions")
