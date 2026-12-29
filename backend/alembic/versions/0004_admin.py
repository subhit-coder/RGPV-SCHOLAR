"""Admin-only query projections and one atomic, actor-attributed catalog command."""

from pathlib import Path

from alembic import op

revision = "0004_admin"
down_revision = "0003_catalog"
branch_labels = None
depends_on = None

# Fixed migration constants only. No client-supplied identifiers.
PROJECTIONS = {
    "branches": "b.id, b.code, b.name, b.xmin::text::bigint AS revision FROM scholar.branches b",
    "semesters": "s.id, s.number, s.xmin::text::bigint AS revision FROM scholar.semesters s",
    "subjects": "s.id, s.code, s.name, s.xmin::text::bigint AS revision FROM scholar.subjects s",
    "versions": """v.id, v.branch_id, v.semester_id, v.subject_id, v.scheme, v.effective_from,
        v.document_version_id, v.status, v.xmin::text::bigint AS revision
        FROM scholar.syllabus_versions v""",
    "units": """u.id, u.syllabus_version_id, u.number, u.title, u.xmin::text::bigint AS revision
        FROM scholar.units u""",
    "topics": """t.id, t.unit_id, t.position, t.title, t.xmin::text::bigint AS revision
        FROM scholar.topics t""",
}
FUNCTIONS = ("catalog_admin()", "write_catalog(text, uuid, bigint, jsonb)")


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION scholar.catalog_admin() RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
        AS $body$
            SELECT r.user_id FROM scholar.user_roles r
            WHERE r.user_id = (SELECT scholar.session_owner()) AND r.role = 'admin'
        $body$
    """)
    for name, projection in PROJECTIONS.items():
        op.execute(f"""
            CREATE VIEW scholar.admin_{name} WITH (security_barrier = true) AS
            SELECT {projection} WHERE (SELECT scholar.catalog_admin()) IS NOT NULL
        """)
    op.execute("""
        CREATE VIEW scholar.admin_sources WITH (security_barrier = true) AS
        SELECT dv.id, d.title, dv.revision, dv.publication_status
        FROM scholar.document_versions dv JOIN scholar.documents d ON d.id = dv.document_id
        WHERE (SELECT scholar.catalog_admin()) IS NOT NULL AND d.kind = 'syllabus'
          AND dv.review_status = 'approved' AND dv.reviewed_by IS NOT NULL
          AND dv.reviewed_at <= CURRENT_TIMESTAMP
          AND dv.publication_status IN ('unpublished','published')
    """)
    op.execute("""
        CREATE VIEW scholar.admin_audit WITH (security_barrier = true) AS
        SELECT a.id, a.actor_id, a.action, a.target_type, a.target_id, a.created_at,
               a.details->'fields' AS fields
        FROM scholar.audit_logs a
        WHERE (SELECT scholar.catalog_admin()) IS NOT NULL AND a.action LIKE 'catalog.%'
    """)
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    op.execute(sql.strip().removesuffix(";"))
    for fn in FUNCTIONS:
        op.execute(
            f"REVOKE ALL ON FUNCTION scholar.{fn} FROM PUBLIC, anon, authenticated, service_role"
        )
        op.execute(f"GRANT EXECUTE ON FUNCTION scholar.{fn} TO scholar_api")
    for name in (*PROJECTIONS, "sources", "audit"):
        op.execute(
            f"REVOKE ALL ON scholar.admin_{name} FROM PUBLIC, anon, authenticated, service_role"
        )
        op.execute(f"GRANT SELECT ON scholar.admin_{name} TO scholar_api")


def downgrade() -> None:
    op.execute("DROP FUNCTION scholar.write_catalog(text, uuid, bigint, jsonb)")
    for name in (*PROJECTIONS, "sources", "audit"):
        op.execute(f"DROP VIEW scholar.admin_{name}")
    op.execute("DROP FUNCTION scholar.catalog_admin()")
