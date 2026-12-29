"""Run the same read-only probe as the HTTP readiness endpoint."""

from pydantic import ValidationError

from app.core.config import Settings
from app.db.session import build_engine, readiness_error


def main() -> int:
    try:
        settings = Settings()
    except ValidationError:
        print("Invalid configuration. Check the host, user, password and absolute CA file path.")
        return 2

    engine = build_engine(settings)
    try:
        error = readiness_error(engine)
    finally:
        if engine is not None:
            engine.dispose()
    if error:
        print(f"Database check failed ({error}). See docs/SUPABASE.md.")
        return 1
    print("Supabase PostgreSQL check passed. SELECT 1 succeeded with verified TLS.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
