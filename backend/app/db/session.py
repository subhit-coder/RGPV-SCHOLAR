"""One bounded SQLAlchemy pool per application process."""

from sqlalchemy import URL, Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app.core.config import Settings


def build_engine(settings: Settings) -> Engine | None:
    """Configure a lazy engine only when the complete database group is present."""
    if settings.supabase_db_password is None:
        return None
    url = URL.create(
        "postgresql+psycopg",
        username=settings.supabase_db_user,
        password=settings.supabase_db_password.get_secret_value(),
        host=settings.supabase_db_host,
        port=5432,
        database="postgres",
    )
    return create_engine(
        url,
        connect_args={
            "sslmode": "verify-full",
            "sslrootcert": str(settings.supabase_db_ca),
            "gssencmode": "disable",
            "connect_timeout": 5,
            "application_name": "rgpv-scholar-ai",
        },
        pool_size=2,
        max_overflow=0,
        pool_timeout=2,
        pool_pre_ping=True,
        hide_parameters=True,
    )


def readiness_error(engine: Engine | None) -> str | None:
    """Return a safe diagnostic code for the CLI. Never return driver exception text."""
    if engine is None:
        return "not_configured"
    try:
        with engine.connect() as connection:
            if connection.scalar(text("SELECT 1")) != 1:
                return "unexpected_result"
    except PoolTimeout:
        return "pool_timeout"
    except SQLAlchemyError, OSError:
        return "connection_failed"
    return None
