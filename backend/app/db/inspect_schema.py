"""Inspect only the PostgreSQL metadata needed for migration planning."""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.session import build_engine


def main() -> int:
    engine = build_engine(Settings())
    if engine is None:
        print("Database configuration missing.")
        return 1
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            info = (
                conn.execute(
                    text("""
                SELECT current_setting('server_version') AS postgres_version,
                       to_regclass('auth.users') IS NOT NULL AS auth_users,
                       has_table_privilege('auth.users', 'REFERENCES') AS can_reference_users,
                       has_database_privilege(current_database(), 'CREATE') AS can_create_schema,
                       to_regnamespace('extensions') IS NOT NULL AS extensions_schema,
                       to_regnamespace('scholar') IS NOT NULL AS scholar_schema,
                       to_regclass('scholar.alembic_version') IS NOT NULL AS revision_table,
                       (SELECT default_version FROM pg_available_extensions
                        WHERE name = 'vector') AS vector_available,
                       (SELECT extversion FROM pg_extension
                        WHERE extname = 'vector') AS vector_installed,
                       (SELECT extnamespace::regnamespace::text FROM pg_extension
                        WHERE extname = 'vector') AS vector_schema
            """)
                )
                .mappings()
                .one()
            )
            for key, value in info.items():
                print(f"{key} = {value}")
    except SQLAlchemyError:
        print("Unable to inspect the database. Verify connection and migration privileges.")
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
