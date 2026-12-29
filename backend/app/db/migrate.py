"""Apply the reviewed development baseline and verify it before committing."""

import os
from pathlib import Path
from uuid import uuid4

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.base import SCHEMA
from app.db.session import build_engine
from app.models import Base
from app.models.catalog import Branch, Semester

REVISION = "0013_uploader"


class VerificationError(Exception):
    """A safe, predefined check failed."""


def require(ok: bool, check: str) -> None:
    if not ok:
        raise VerificationError(check)


def migrate(connection: sa.Connection) -> str | None:
    """Keep Alembic inside one externally managed transaction."""
    connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    connection.exec_driver_sql("SET LOCAL statement_timeout = '30s'")
    require(connection.scalar(sa.text("SELECT pg_try_advisory_xact_lock(7246198301)")), "locked")
    exists = connection.scalar(sa.text("SELECT to_regnamespace('scholar') IS NOT NULL"))
    revision = None
    if exists:
        revision = MigrationContext.configure(
            connection, opts={"version_table_schema": SCHEMA}
        ).get_current_revision()
        require(
            revision
            in {
                "0001_scholar",
                "0002_auth",
                "0003_catalog",
                "0004_admin",
                "0005_storage",
                "0006_extraction",
                "0007_review",
                "0008_indexing",
                "0009_retrieval",
                "0010_answers",
                "0011_pyq",
                "0012_chat",
                REVISION,
            },
            "unrecognized_existing_schema",
        )
    else:
        connection.exec_driver_sql("CREATE SCHEMA scholar")

    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    config.attributes["connection"] = connection
    command.upgrade(config, REVISION)
    if revision in {None, "0001_scholar"}:
        password = os.environ.get("RGPV_NEW_API_PASSWORD")
        require(bool(password and len(password) >= 32), "missing_runtime_credential")
        # libpq sets the new login's password without embedding plaintext in migration SQL.
        connection.connection.driver_connection.pgconn.change_password(
            b"scholar_api", password.encode()
        )
    if revision not in {
        "0006_extraction",
        "0007_review",
        "0008_indexing",
        "0009_retrieval",
        "0010_answers",
        "0011_pyq",
        "0012_chat",
        REVISION,
    }:
        password = os.environ.get("RGPV_NEW_WORKER_PASSWORD")
        require(bool(password and len(password) >= 32), "missing_worker_credential")
        connection.connection.driver_connection.pgconn.change_password(
            b"scholar_worker", password.encode()
        )
    print(
        "Alembic revision already present." if revision == REVISION else "Uploader revision staged."
    )
    return revision


def verify_schema(connection: sa.Connection) -> None:
    """Check live metadata, extension and grants without accessing student records."""
    revision = connection.scalar(sa.text("SELECT version_num FROM scholar.alembic_version"))
    require(revision == REVISION, "revision")
    tables = dict(
        connection.execute(
            sa.text("""
        SELECT relname, relrowsecurity
        FROM pg_class WHERE relnamespace = 'scholar'::regnamespace AND relkind = 'r'
    """)
        ).all()
    )
    expected = {table.name for table in Base.metadata.tables.values()} | {"alembic_version"}
    require(set(tables) == expected, "table_inventory")
    require(all(tables.values()), "row_level_security")
    accessible = connection.scalar(
        sa.text("""
        SELECT count(*) FROM pg_roles
        WHERE rolname IN ('anon','authenticated','service_role')
          AND has_schema_privilege(oid, 'scholar', 'USAGE')
    """)
    )
    require(accessible == 0, "schema_permissions")
    roles = set(connection.scalars(sa.text("SELECT name FROM scholar.roles")))
    require(roles == {"student", "reviewer", "admin", "uploader"}, "role_catalog")
    require(
        connection.scalar(
            sa.text("""
        SELECT rolcanlogin AND NOT rolsuper AND NOT rolbypassrls AND NOT rolcreaterole
               AND NOT rolcreatedb AND NOT rolinherit
               AND NOT has_table_privilege(oid, 'scholar.user_roles', 'INSERT')
               AND NOT has_table_privilege(oid, 'scholar.upload_authorization',
                                           'SELECT,INSERT,UPDATE,DELETE')
               AND NOT has_table_privilege(oid, 'auth.users', 'SELECT')
               AND NOT has_table_privilege(oid, 'auth.sessions', 'SELECT')
        FROM pg_roles WHERE rolname = 'scholar_api'
    """)
        ),
        "runtime_role",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_policies
        WHERE schemaname='scholar' AND 'scholar_api'=ANY(roles)
    """)
        )
        == 6,
        "runtime_policies",
    )

    require(
        connection.scalar(
            sa.text("""
            SELECT count(*) FROM pg_class
            WHERE relnamespace = 'scholar'::regnamespace AND relkind='v'
              AND relname IN ('catalog_versions','catalog_outline')
              AND 'security_barrier=true'=ANY(reloptions)
              AND has_table_privilege('scholar_api', oid, 'SELECT')
              AND NOT has_table_privilege('scholar_api', oid, 'INSERT, UPDATE, DELETE')
        """)
        )
        == 2,
        "catalog_views",
    )
    require(
        connection.scalar(
            sa.text("""
            SELECT count(*) FROM pg_class
            WHERE relnamespace = 'scholar'::regnamespace AND relkind='r'
              AND relname IN ('branches','semesters','subjects','syllabus_versions',
                              'units','topics','documents','document_versions')
              AND NOT has_any_column_privilege('scholar_api', oid, 'SELECT, INSERT, UPDATE')
              AND NOT has_table_privilege('scholar_api', oid, 'DELETE')
        """)
        )
        == 8,
        "catalog_tables_private",
    )

    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_class
        WHERE relnamespace = 'scholar'::regnamespace AND relkind='v'
          AND relname IN ('admin_branches','admin_semesters','admin_subjects','admin_versions',
                          'admin_units','admin_topics','admin_sources','admin_audit')
          AND 'security_barrier=true'=ANY(reloptions)
          AND has_table_privilege('scholar_api',oid,'SELECT')
          AND NOT has_table_privilege('scholar_api',oid,'INSERT, UPDATE, DELETE')
    """)
        )
        == 8,
        "admin_views",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_proc p
        WHERE p.oid IN ('scholar.catalog_admin()'::regprocedure,
                        'scholar.write_catalog(text,uuid,bigint,jsonb)'::regprocedure)
          AND p.prosecdef AND has_function_privilege('scholar_api',p.oid,'EXECUTE')
          AND NOT EXISTS (SELECT 1 FROM pg_roles r
                          WHERE rolname IN ('anon','authenticated','service_role')
                          AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
          AND NOT has_table_privilege('scholar_api','scholar.audit_logs',
                                      'SELECT,INSERT,UPDATE,DELETE')
    """)
        )
        == 2,
        "admin_permissions",
    )

    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_class WHERE relnamespace='scholar'::regnamespace
          AND relkind='v' AND relname IN ('admin_uploads','admin_documents')
          AND 'security_barrier=true'=ANY(reloptions)
          AND has_table_privilege('scholar_api',oid,'SELECT')
          AND NOT has_table_privilege('scholar_api',oid,'INSERT, UPDATE, DELETE')
          AND NOT has_table_privilege('scholar_api','scholar.upload_tickets',
                                      'SELECT, INSERT, UPDATE, DELETE')
    """)
        )
        == 2,
        "storage_views",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT 'security_barrier=true'=ANY(c.reloptions)
          AND has_table_privilege('scholar_api',c.oid,'SELECT')
          AND NOT has_table_privilege('scholar_api',c.oid,'INSERT, UPDATE, DELETE')
          AND NOT EXISTS (SELECT 1 FROM pg_roles r
                          WHERE rolname IN ('anon','authenticated','service_role','scholar_worker')
                          AND has_table_privilege(r.oid,c.oid,'SELECT'))
        FROM pg_class c WHERE c.oid=to_regclass('scholar.upload_receipts')
    """)
        ),
        "upload_receipt_permissions",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_proc p WHERE p.oid IN (
            'scholar.reserve_pdf(text,integer,integer,jsonb)'::regprocedure,
            'scholar.complete_pdf(uuid,jsonb)'::regprocedure)
          AND p.prosecdef AND has_function_privilege('scholar_api',p.oid,'EXECUTE')
          AND NOT EXISTS (SELECT 1 FROM pg_roles r
                          WHERE rolname IN ('anon','authenticated','service_role')
                          AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
    """)
        )
        == 2,
        "storage_functions",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT rolcanlogin AND NOT rolsuper AND NOT rolbypassrls AND NOT rolcreaterole
          AND NOT rolcreatedb AND NOT rolinherit AND NOT rolreplication
          AND has_schema_privilege(r.oid,'scholar','USAGE')
          AND NOT has_table_privilege(r.oid,'auth.users','SELECT')
          AND NOT has_table_privilege(r.oid,'auth.sessions','SELECT')
          AND NOT EXISTS (SELECT 1 FROM pg_class c WHERE relnamespace='scholar'::regnamespace
                          AND relkind IN ('r','v')
                          AND (has_any_column_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE')
                               OR has_table_privilege(r.oid,c.oid,'DELETE,TRUNCATE')))
        FROM pg_roles r WHERE rolname='scholar_worker'
    """)
        ),
        "worker_role",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_proc p WHERE p.oid IN (
            'scholar.claim_extraction(uuid)'::regprocedure,
            'scholar.save_extraction(uuid,integer,jsonb)'::regprocedure,
            'scholar.fail_extraction(uuid,integer,text)'::regprocedure,
            'scholar.retry_extraction(uuid)'::regprocedure)
          AND p.prosecdef
          AND has_function_privilege('scholar_api',p.oid,'EXECUTE')=(proname='retry_extraction')
          AND has_function_privilege('scholar_worker',p.oid,'EXECUTE')=(proname<>'retry_extraction')
          AND NOT EXISTS (SELECT 1 FROM pg_roles r
                          WHERE rolname IN ('anon','authenticated','service_role')
                          AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
    """)
        )
        == 4,
        "extraction_functions",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_class WHERE relnamespace='scholar'::regnamespace
          AND relkind='v' AND relname IN ('admin_extraction_jobs','admin_extracted_pages')
          AND 'security_barrier=true'=ANY(reloptions)
          AND has_table_privilege('scholar_api',oid,'SELECT')
          AND NOT has_table_privilege('scholar_api',oid,'INSERT, UPDATE, DELETE')
          AND NOT has_table_privilege('scholar_api','scholar.document_pages',
                                      'SELECT, INSERT, UPDATE, DELETE')
    """)
        )
        == 2,
        "extraction_views",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_class WHERE relnamespace='scholar'::regnamespace
          AND relkind='v' AND relname IN ('review_documents','review_pages','review_history',
                  'review_questions','admin_publication_preview')
          AND 'security_barrier=true'=ANY(reloptions)
          AND has_table_privilege('scholar_api',oid,'SELECT')
          AND NOT has_table_privilege('scholar_api',oid,'INSERT,UPDATE,DELETE')
          AND NOT has_table_privilege('scholar_api','scholar.review_events',
                                      'SELECT,INSERT,UPDATE,DELETE,TRUNCATE')
    """)
        )
        == 5,
        "review_views",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_proc p WHERE p.oid IN (
             'scholar.review_document(uuid,bigint,text,jsonb)'::regprocedure,
             'scholar.record_verified_exam(uuid,uuid,uuid,jsonb)'::regprocedure,
             'scholar.can_review()'::regprocedure)
          AND p.prosecdef=(p.proname<>'record_verified_exam')
          AND has_function_privilege('scholar_api',p.oid,'EXECUTE')=p.prosecdef
          AND NOT EXISTS (SELECT 1 FROM pg_roles r
              WHERE rolname IN ('anon','authenticated','service_role','scholar_worker')
                AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
    """)
        )
        == 3,
        "review_functions",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_class WHERE relnamespace='scholar'::regnamespace
          AND relkind='v' AND relname IN ('admin_index_jobs','admin_index_chunks')
          AND 'security_barrier=true'=ANY(reloptions)
          AND has_table_privilege('scholar_api',oid,'SELECT')
          AND NOT has_table_privilege('scholar_api',oid,'INSERT,UPDATE,DELETE')
          AND NOT EXISTS (SELECT 1 FROM pg_class t WHERE t.relnamespace='scholar'::regnamespace
                  AND t.relname IN ('index_plans','chunk_spans','embedding_models',
                                    'document_chunks','embeddings')
                  AND has_table_privilege('scholar_api',t.oid,'SELECT,INSERT,UPDATE,DELETE'))
    """)
        )
        == 2,
        "index_views",
    )
    require(
        connection.scalar(
            sa.text("""
        SELECT count(*) FROM pg_proc p WHERE p.pronamespace='scholar'::regnamespace
            AND proname IN ('index_signature','index_sections','request_index',
                            'claim_index','save_index','fail_index')
            AND p.prosecdef=(proname NOT IN ('index_signature','index_sections'))
            AND has_function_privilege('scholar_api',p.oid,'EXECUTE')=(proname='request_index')
            AND has_function_privilege('scholar_worker',p.oid,'EXECUTE')=
                   (proname IN ('claim_index','save_index','fail_index'))
            AND NOT EXISTS (SELECT 1 FROM pg_roles r WHERE
               rolname IN ('anon','authenticated','service_role')
               AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
    """)
        )
        == 6,
        "index_permissions",
    )
    require(
        connection.scalar(
            sa.text("""
            SELECT count(*) FROM pg_proc p WHERE p.pronamespace='scholar'::regnamespace
              AND p.proname='retrieve_chunks' AND p.prosecdef
              AND has_function_privilege('scholar_api',p.oid,'EXECUTE')
              AND NOT EXISTS (SELECT 1 FROM pg_roles r
                  WHERE rolname IN ('anon','authenticated','service_role','scholar_worker')
                  AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
        """)
        )
        == 1,
        "retrieval_permissions",
    )
    require(
        connection.scalar(
            sa.text("""
            SELECT count(*) FROM pg_proc p WHERE p.pronamespace='scholar'::regnamespace
              AND p.proname='finish_answer' AND p.prosecdef
              AND has_function_privilege('scholar_api',p.oid,'EXECUTE')
              AND NOT EXISTS (SELECT 1 FROM pg_roles r
                  WHERE rolname IN ('anon','authenticated','service_role','scholar_worker')
                  AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
        """)
        )
        == 1,
        "answer_permissions",
    )
    require(
        connection.scalar(
            sa.text("""
            SELECT count(*) FROM pg_class v WHERE v.relnamespace='scholar'::regnamespace
              AND v.relkind='v' AND v.relname IN ('pyq_questions','review_pyq_families')
              AND 'security_barrier=true'=ANY(v.reloptions)
              AND has_table_privilege('scholar_api',v.oid,'SELECT')
              AND NOT has_table_privilege('scholar_api',v.oid,'INSERT,UPDATE,DELETE')
              AND NOT EXISTS (SELECT 1 FROM pg_roles r WHERE rolname IN
                    ('anon','authenticated','service_role','scholar_worker')
                  AND has_table_privilege(r.oid,v.oid,'SELECT'))
              AND NOT EXISTS (SELECT 1 FROM pg_class t WHERE t.relnamespace=v.relnamespace
                AND t.relname IN ('exam_papers','exam_questions','question_unit_mappings',
                   'question_families','question_family_members')
                AND has_any_column_privilege('scholar_api',t.oid,'SELECT,INSERT,UPDATE'))
        """)
        )
        == 2,
        "pyq_views",
    )
    require(
        connection.scalar(
            sa.text("""
            SELECT count(*) FROM pg_proc p WHERE p.pronamespace='scholar'::regnamespace
              AND p.proname IN ('record_exam_v7','review_pyq_family')
              AND p.prosecdef=(p.proname='review_pyq_family')
              AND has_function_privilege('scholar_api',p.oid,'EXECUTE')=p.prosecdef
              AND NOT EXISTS (SELECT 1 FROM pg_roles r WHERE rolname IN
                    ('anon','authenticated','service_role','scholar_worker')
                  AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
        """)
        )
        == 2,
        "pyq_commands",
    )
    require(
        connection.scalar(
            sa.text("""
            SELECT count(*) FROM pg_proc p WHERE p.pronamespace='scholar'::regnamespace
              AND p.proname IN ('write_chat','chat_quote_visible') AND p.prosecdef
              AND has_function_privilege('scholar_api',p.oid,'EXECUTE')
              AND NOT EXISTS (SELECT 1 FROM pg_roles r WHERE rolname IN
                    ('anon','authenticated','service_role','scholar_worker')
                  AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
              AND NOT EXISTS (SELECT 1 FROM pg_class t WHERE t.relnamespace=p.pronamespace
                  AND t.relname IN ('conversations','messages','feedback')
                  AND (has_any_column_privilege('scholar_api',t.oid,'INSERT,UPDATE')
                       OR has_table_privilege('scholar_api',t.oid,'DELETE,TRUNCATE')))
        """)
        )
        == 2,
        "chat_permissions",
    )
    indexes = set(
        connection.scalars(
            sa.text("""
        SELECT indexname FROM pg_indexes WHERE schemaname = 'scholar'
    """)
        )
    )
    expected_indexes = {
        idx.name for table in Base.metadata.tables.values() for idx in table.indexes
    }
    require(expected_indexes <= indexes, "indexes")
    vector = connection.execute(
        sa.text("""
        SELECT extversion, extensions.vector_dims('[1,0,0]'::extensions.vector),
               '[1,0,0]'::extensions.vector OPERATOR(extensions.<=>) '[0,1,0]'::extensions.vector
        FROM pg_extension WHERE extname='vector' AND extnamespace='extensions'::regnamespace
    """)
    ).one()
    require(vector[1:] == (3, 1.0), "vector_distance")
    print(
        f"{revision}: {len(expected) - 1} application tables, {len(tables)} RLS checks, "
        f"{len(expected_indexes)} explicit indexes, 3 roles. Client schema access denied."
    )
    print(f"pgvector {vector[0]} dimension and cosine checks passed.")


def verify_crud(connection: sa.Connection) -> None:
    """Use a savepoint inside the migration transaction. Never persist test data."""
    marker = uuid4()
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        branch = Branch(id=marker, code=f"TEST-{marker.hex}", name="Synthetic CRUD fixture")
        session.add(branch)
        session.flush()
        session.refresh(branch)
        require(branch.name == "Synthetic CRUD fixture", "read")
        branch.name = "Synthetic updated fixture"
        session.flush()
        session.refresh(branch)
        require(branch.name == "Synthetic updated fixture", "update")
        session.delete(branch)
        session.flush()
        require(session.get(Branch, marker) is None, "delete")

        try:
            with session.begin_nested():
                session.add(Semester(number=0))
                session.flush()
        except sa.exc.IntegrityError as exc:
            require(getattr(exc.orig, "sqlstate", None) == "23514", "check_violation")
        else:
            raise VerificationError("invalid_semester_accepted")
        # Leave a sentinel in the savepoint to prove rollback removed it.
        session.add(Branch(id=marker, code=f"TEST-{marker.hex}", name="Synthetic rollback fixture"))
        session.flush()
        session.rollback()
    require(connection.scalar(sa.select(Branch.id).where(Branch.id == marker)) is None, "rollback")
    print("CRUD, rejected invalid semester and savepoint rollback verified.")


def main() -> int:
    settings = Settings()
    if settings.app_env != "development":
        print("This baseline runner is restricted to development.")
        return 2
    engine = build_engine(settings)
    if engine is None:
        print("Database configuration required.")
        return 2

    @sa.event.listens_for(engine, "handle_error")
    def database_diagnostic(context):
        error = context.original_exception
        code = getattr(error, "sqlstate", None)
        if code not in {"P0001", "P0002", "23514", "42501", "22023"}:
            statement = context.statement or ""
            step = next(
                (
                    key
                    for key in (
                        "write_chat",
                        "conversations",
                        "messages",
                        "start_request",
                        "SAVEPOINT",
                    )
                    if key in statement
                ),
                "other",
            )
            print(
                "Migration diagnostic",
                step,
                type(error).__name__,
                code,
                "disconnect",
                context.is_disconnect,
                flush=True,
            )

    try:
        with engine.begin() as connection:
            previous = migrate(connection)
            verify_schema(connection)
            verify_crud(connection)
            from app.db.verify_admin import verify_admin
            from app.db.verify_auth import verify_isolation
            from app.db.verify_catalog import verify_catalog
            from app.db.verify_index import verify_index
            from app.db.verify_pyq import verify_pyq
            from app.db.verify_retrieval import verify_retrieval
            from app.db.verify_review import verify_review

            verify_retrieval(connection, chat=True)
            verify_isolation(connection)
            if previous not in {"0011_pyq", REVISION}:
                verify_pyq(connection)
                verify_retrieval(connection, answers=True)
                verify_index(connection)
                verify_review(connection)
                verify_catalog(connection)
                verify_admin(connection)
        print("Development transaction committed.")
    except VerificationError as exc:
        print(f"Verification failed: {exc}. Transaction aborted.")
        return 1
    except sa.exc.SQLAlchemyError as exc:
        state = getattr(getattr(exc, "orig", None), "sqlstate", None)
        print(f"Database error: {type(exc).__name__}, SQLSTATE {state}. Inspect before retrying.")
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    # The imported verification modules share this exception class with the runner.
    from app.db.migrate import main as run

    raise SystemExit(run())
