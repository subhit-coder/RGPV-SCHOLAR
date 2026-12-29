"""Explicitly enabled check against an actual Supabase project."""

import os

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.cloud
@pytest.mark.skipif(os.getenv("RGPV_RUN_CLOUD_TESTS") != "1", reason="Cloud check requires opt-in")
def test_supabase_readiness() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_env in {"test", "development"}
    assert settings.supabase_db_password is not None, "Provide a dedicated Supabase configuration"
    with TestClient(create_app(settings)) as client:
        response = client.get("/health/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
