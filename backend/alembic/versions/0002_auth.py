"""Restricted API login, verified session bootstrap and owner-only database policies."""

from alembic import op

revision = "0002_auth"
down_revision = "0001_scholar"
branch_labels = None
depends_on = None

# This setting is transaction-local. Only the trusted API login receives these grants.
OWNER = "(SELECT scholar.session_owner())"
POLICIES = {
    "profiles": f"id = {OWNER}",
    "user_roles": f"user_id = {OWNER}",
    "conversations": f"user_id = {OWNER}",
    "messages": "EXISTS (SELECT 1 FROM scholar.conversations c WHERE c.id = conversation_id)",
    "feedback": "EXISTS (SELECT 1 FROM scholar.messages m WHERE m.id = message_id)",
}


def upgrade() -> None:
    op.execute("CREATE ROLE scholar_api LOGIN NOINHERIT NOCREATEDB NOCREATEROLE")
    op.execute("GRANT USAGE ON SCHEMA scholar TO scholar_api")
    op.execute("""
        CREATE FUNCTION scholar.session_owner()
        RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
        AS $body$
            SELECT s.user_id FROM auth.sessions s JOIN auth.users u ON u.id = s.user_id
            WHERE s.id = nullif(pg_catalog.current_setting('scholar.session_id', true), '')::uuid
              AND (s.not_after IS NULL OR s.not_after > pg_catalog.now())
              AND u.email_confirmed_at IS NOT NULL AND u.deleted_at IS NULL
              AND NOT u.is_anonymous
              AND (u.banned_until IS NULL OR u.banned_until <= pg_catalog.now())
        $body$
    """)
    op.execute(
        "REVOKE ALL ON FUNCTION scholar.session_owner() "
        "FROM PUBLIC, anon, authenticated, service_role"
    )
    op.execute("GRANT EXECUTE ON FUNCTION scholar.session_owner() TO scholar_api")
    op.execute("""
        CREATE FUNCTION scholar.start_request(subject uuid, active_session uuid)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
        AS $body$
        BEGIN
            PERFORM pg_catalog.set_config('scholar.session_id', active_session::text, true);
            IF subject IS NULL OR scholar.session_owner() IS DISTINCT FROM subject THEN
                PERFORM pg_catalog.set_config('scholar.session_id', '', true);
                RETURN false;
            END IF;
            INSERT INTO scholar.profiles (id) VALUES (subject) ON CONFLICT (id) DO NOTHING;
            IF FOUND THEN
                INSERT INTO scholar.user_roles (user_id, role) VALUES (subject, 'student');
            END IF;
            RETURN true;
        END;
        $body$
    """)
    op.execute(
        "REVOKE ALL ON FUNCTION scholar.start_request(uuid, uuid) "
        "FROM PUBLIC, anon, authenticated, service_role"
    )
    op.execute("GRANT EXECUTE ON FUNCTION scholar.start_request(uuid, uuid) TO scholar_api")
    for table, predicate in POLICIES.items():
        op.execute(f"GRANT SELECT ON scholar.{table} TO scholar_api")
        op.execute(
            f"CREATE POLICY own_rows ON scholar.{table} FOR SELECT TO scholar_api "
            f"USING ({predicate})"
        )
    op.execute("GRANT UPDATE(display_name, language) ON scholar.profiles TO scholar_api")
    op.execute(
        f"CREATE POLICY edit_self ON scholar.profiles FOR UPDATE TO scholar_api "
        f"USING (id = {OWNER}) WITH CHECK (id = {OWNER})"
    )


def downgrade() -> None:
    op.execute("DROP POLICY edit_self ON scholar.profiles")
    op.execute("REVOKE UPDATE(display_name, language) ON scholar.profiles FROM scholar_api")
    for table in reversed(POLICIES):
        op.execute(f"DROP POLICY own_rows ON scholar.{table}")
        op.execute(f"REVOKE SELECT ON scholar.{table} FROM scholar_api")
    op.execute("DROP FUNCTION scholar.start_request(uuid, uuid)")
    op.execute("DROP FUNCTION scholar.session_owner()")
    op.execute("REVOKE USAGE ON SCHEMA scholar FROM scholar_api")
    op.execute("DROP ROLE scholar_api")
