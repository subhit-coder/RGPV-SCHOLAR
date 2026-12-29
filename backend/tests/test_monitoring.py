import logging

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_reports_aggregates_without_raw_paths_queries_or_content(caplog):
    app = create_app(Settings(app_env="test", _env_file=None))
    with caplog.at_level(logging.INFO, logger="app.core.monitoring"), TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
        assert client.get("/private-unmatched?token=sample-never-log").status_code == 404
        response = client.get("/health/live")
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert client.get("/metrics").status_code == 404
    messages = [r.getMessage() for r in caplog.records if r.name == "app.core.monitoring"]
    assert len(messages) == 1
    msg = messages[0]
    assert all(
        text in msg for text in ('"liveness"', '"db_readiness"', '"other"', '"5xx"', '"4xx"')
    )
    assert "private-unmatched" not in msg and "sample-never-log" not in msg
    assert not app.state.request_counts.drain()


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_hosted_mode_does_not_start_without_dependencies(environment):
    with pytest.raises(ValueError, match="Hosted API requires"):
        create_app(Settings(app_env=environment, _env_file=None))
