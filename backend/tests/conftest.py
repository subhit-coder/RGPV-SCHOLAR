import os
from pathlib import Path

import pytest

from app.core.config import Settings


@pytest.fixture(autouse=True)
def isolate_database_settings(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> None:
    """Only opt-in cloud tests may read the process database credentials."""
    if request.node.get_closest_marker("cloud") is None:
        for name in tuple(os.environ):
            if name.startswith("SUPABASE_") or name == "WEB_ORIGIN":
                monkeypatch.delenv(name)


@pytest.fixture
def hosted_settings():
    """Configuration shape only. No hosted credentials or network calls."""

    def settings(environment):
        return Settings(
            _env_file=None,
            app_env=environment,
            web_origin="https://app.example.com",
            supabase_db_host="db.synthetic.supabase.co",
            supabase_db_user="scholar_api",
            supabase_db_password="synthetic-only",
            supabase_db_ca=Path(__file__).resolve(),
            supabase_publishable_key="sb_publishable_synthetic",
            supabase_storage_key="sb_secret_fixture000000000000000",
        )

    return settings
