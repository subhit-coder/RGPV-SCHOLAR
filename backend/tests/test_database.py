"""Local tests use synthetic connection parameters and never contact a database."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import event
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core.config import Settings
from app.db.check import main
from app.db.session import build_engine, readiness_error
from app.main import create_app

SYNTHETIC_PASSWORD = "test-only:@/%+#"


def database_settings(**overrides: object) -> Settings:
    fields = {
        "app_env": "test",
        "supabase_db_host": "synthetic.pooler.supabase.com",
        "supabase_db_user": "scholar_api.synthetic",
        "supabase_db_password": SYNTHETIC_PASSWORD,
        "supabase_db_ca": Path(__file__).resolve(),
    }
    return Settings(_env_file=None, **(fields | overrides))


def test_unconfigured_readiness_is_not_liveness() -> None:
    with TestClient(create_app(Settings(app_env="test", _env_file=None))) as client:
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.headers["cache-control"] == "no-store"
        assert response.json() == {"status": "unavailable"}
        assert client.get("/health/live").status_code == 200
        spec = client.get("/openapi.json").json()
        assert "503" in spec["paths"]["/health/ready"]["get"]["responses"]


def test_incomplete_settings_fail_closed() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, supabase_db_user="probe")


@pytest.mark.parametrize(
    "overrides",
    [
        {"supabase_db_host": "synthetic.pooler.supabase.com.example.org"},
        {"supabase_db_host": "synthetic.pooler.supabase.com:6543"},
        {"supabase_db_host": "db.synthetic.supabase.co"},
        {"supabase_db_user": "probe"},
        {"supabase_db_password": ""},
        {"supabase_db_ca": None},
        {"supabase_db_user": "postgres.synthetic", "app_env": "production"},
    ],
)
def test_reject_invalid_or_privileged_configuration(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError) as exc:
        database_settings(**overrides)
    assert SYNTHETIC_PASSWORD not in str(exc.value)


def test_direct_url_preserves_password_without_logging_it() -> None:
    settings = database_settings(
        supabase_db_host="db.synthetic.supabase.co", supabase_db_user="app"
    )
    engine = build_engine(settings)
    assert engine is not None
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.url.password == SYNTHETIC_PASSWORD
        assert SYNTHETIC_PASSWORD not in repr(settings)
        assert SYNTHETIC_PASSWORD not in repr(engine)
        assert engine.hide_parameters
    finally:
        engine.dispose()


def test_driver_failure_is_private_and_pool_is_disposed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with TestClient(create_app(database_settings())) as client:
        engine = client.app.state.db_engine
        pool = engine.pool
        attempts = []

        @event.listens_for(engine, "do_connect")
        def intercept(dialect, record, args, params):
            attempts.append(params)
            raise OperationalError("SELECT 1", None, RuntimeError(SYNTHETIC_PASSWORD))

        assert client.get("/health/live").status_code == 200
        assert not attempts
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}
        assert attempts[0]["sslmode"] == "verify-full"
        assert attempts[0]["sslrootcert"] == str(Path(__file__).resolve())
        assert attempts[0]["connect_timeout"] == 5
        assert attempts[0]["port"] == 5432
        assert SYNTHETIC_PASSWORD not in capsys.readouterr().err
    assert engine.pool is not pool


def test_cli_invalid_configuration_redacts_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SUPABASE_DB_HOST", "invalid.example")
    monkeypatch.setenv("SUPABASE_DB_PASSWORD", SYNTHETIC_PASSWORD)
    assert main() == 2
    assert SYNTHETIC_PASSWORD not in capsys.readouterr().out


@pytest.mark.parametrize("schema_available", [False, True])
def test_api_readiness_requires_student_and_uploader_views(
    monkeypatch: pytest.MonkeyPatch, schema_available: bool
) -> None:
    class Probe:
        statements: list[str]

        def __init__(self) -> None:
            self.statements = []

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalar(self, statement):
            sql = str(statement)
            self.statements.append(sql)
            if sql == "SELECT 1":
                return 1
            for view in ("catalog_versions", "catalog_outline", "pyq_questions", "upload_receipts"):
                assert f"scholar.{view} WHERE false" in sql
            if not schema_available:
                raise ProgrammingError(sql, None, RuntimeError("missing private view"))
            return 1

    probe = Probe()
    with TestClient(create_app(database_settings())) as client:
        engine = client.app.state.db_engine
        monkeypatch.setattr(engine, "connect", lambda: probe)
        # The pre-migration CLI intentionally still checks the connection only.
        assert readiness_error(engine) is None
        assert probe.statements == ["SELECT 1"]
        assert client.get("/health/live").status_code == 200
        response = client.get("/health/ready")
        assert response.status_code == (200 if schema_available else 503)
        assert response.json() == {"status": "ready" if schema_available else "unavailable"}
        assert len(probe.statements) == 3
