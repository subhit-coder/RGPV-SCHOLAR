from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(Settings(app_env="test", _env_file=None))) as client:
        yield client


def test_liveness_is_minimal(client: TestClient) -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"status": "ok"}


def test_liveness_rejects_writes(client: TestClient) -> None:
    assert client.post("/health/live").status_code == 405


def test_openapi_describes_liveness(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "RGPV Scholar AI"
    assert "200" in schema["paths"]["/health/live"]["get"]["responses"]


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_nonlocal_docs_disabled(environment: str, hosted_settings) -> None:
    with TestClient(create_app(hosted_settings(environment))) as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert client.get(path).status_code == 404
        assert client.get("/health/live").status_code == 200
