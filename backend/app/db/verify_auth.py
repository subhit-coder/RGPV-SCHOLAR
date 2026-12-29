"""Rollback-only two-user permission checks for the approved development project."""

from uuid import uuid4

import sqlalchemy as sa

from app.core.config import Settings
from app.db.migrate import VerificationError, require
from app.db.session import build_engine


def verify_isolation(conn: sa.Connection) -> None:
    """Exercise the actual database role under a savepoint, including session revocation."""
    users = [{"uid": uuid4(), "sid": uuid4()} for _ in range(2)]
    first, second = users
    probe = sa.text("SELECT scholar.start_request(:uid, :sid)")
    test = conn.begin_nested()
    try:
        conn.exec_driver_sql("GRANT scholar_api TO postgres WITH SET TRUE")
        conn.execute(
            sa.text("""
            INSERT INTO auth.users(id,email_confirmed_at,is_anonymous)
            VALUES (:uid, now(), false)
        """),
            [{"uid": u["uid"]} for u in users],
        )
        conn.execute(sa.text("INSERT INTO auth.sessions(id,user_id) VALUES (:sid,:uid)"), users)
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        require(conn.scalar(sa.text("SELECT count(*) FROM scholar.profiles")) == 0, "no_identity")
        for user in users:
            require(conn.scalar(probe, user), "session_bootstrap")
            require(
                conn.scalars(sa.text("SELECT id FROM scholar.profiles")).all() == [user["uid"]],
                "profile_isolation",
            )
            require(
                conn.scalars(sa.text("SELECT role FROM scholar.user_roles")).all() == ["student"],
                "student_only",
            )
        require(
            conn.execute(
                sa.text("UPDATE scholar.profiles SET language='hi' WHERE id=:uid"), first
            ).rowcount
            == 0,
            "deny_cross_account_update",
        )
        require(
            conn.execute(
                sa.text("UPDATE scholar.profiles SET language='hi' WHERE id=:uid"), second
            ).rowcount
            == 1,
            "allow_own_update",
        )
        try:
            with conn.begin_nested():
                conn.execute(
                    sa.text("INSERT INTO scholar.user_roles(user_id,role) VALUES (:uid,'admin')"),
                    second,
                )
        except sa.exc.DBAPIError as exc:
            require(exc.orig.sqlstate == "42501", "denied_by_privileges")
        else:
            raise VerificationError("role_escalation_allowed")

        # Only the migration owner creates the synthetic private records.
        conn.exec_driver_sql("RESET ROLE")
        conn.execute(
            sa.text("""
            WITH fixture AS (SELECT CAST(:label AS text) AS label),
            b AS (INSERT INTO scholar.branches(code,name)
                  SELECT label,label FROM fixture RETURNING id),
            s AS (INSERT INTO scholar.subjects(code,name)
                  SELECT label,label FROM fixture RETURNING id),
            v AS (INSERT INTO scholar.syllabus_versions(branch_id,subject_id,semester_id,scheme)
              SELECT b.id,s.id,:semester,label FROM b,s,fixture RETURNING id),
            c AS (INSERT INTO scholar.conversations(user_id,syllabus_version_id,title)
              SELECT :uid,id,label FROM v,fixture RETURNING id),
            m AS (INSERT INTO scholar.messages(conversation_id,turn_id,role,content)
              SELECT id,gen_random_uuid(),'assistant',label FROM c,fixture RETURNING id)
            INSERT INTO scholar.feedback(message_id,rating) SELECT id,5 FROM m
        """),
            {
                "label": f"TEST-{uuid4().hex}",
                "uid": first["uid"],
                "semester": conn.scalar(sa.text("SELECT id FROM scholar.semesters WHERE number=1"))
                or conn.scalar(
                    sa.text("INSERT INTO scholar.semesters(number) VALUES (1) RETURNING id")
                ),
            },
        )
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        for user, count in ((first, 1), (second, 0)):
            require(conn.scalar(probe, user), "session_lookup")
            counts = conn.execute(
                sa.text("""
                SELECT (SELECT count(*) FROM scholar.conversations),
                       (SELECT count(*) FROM scholar.messages),
                       (SELECT count(*) FROM scholar.feedback)
            """)
            ).one()
            require(tuple(counts) == (count,) * 3, "history_isolation")
        require(
            not conn.scalar(probe, {"uid": first["uid"], "sid": second["sid"]}), "wrong_subject"
        )
        require(conn.scalar(sa.text("SELECT scholar.session_owner()")) is None, "clear_context")
        conn.exec_driver_sql("RESET ROLE")
        conn.execute(sa.text("DELETE FROM auth.sessions WHERE id=:sid"), first)
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        require(not conn.scalar(probe, first), "revoked_session")
    finally:
        test.rollback()
    require(
        conn.scalar(
            sa.text("SELECT count(*) FROM auth.users WHERE id IN (:a,:b)"),
            {"a": first["uid"], "b": second["uid"]},
        )
        == 0,
        "fixture_cleanup",
    )
    print("Two-user isolation, profile writes, privilege denial, revocation and rollback passed.")


def main() -> int:
    settings = Settings()
    engine = build_engine(settings)
    if settings.app_env != "development" or engine is None:
        return 2
    try:
        with engine.connect() as conn:
            with conn.begin():
                verify_isolation(conn)
    except VerificationError as exc:
        print(f"Verification failed: {exc}")
        return 1
    except sa.exc.DBAPIError as exc:
        print(f"Database check failed: {exc.orig.sqlstate}")
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
