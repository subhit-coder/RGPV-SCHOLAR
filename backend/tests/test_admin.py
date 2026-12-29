"""Admin HTTP contracts, error redaction and actual migration SQL shape."""

from contextlib import contextmanager
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.admin import repository as repo
from app.admin import schemas as m
from app.api import admin
from app.api.auth import identity
from app.auth.provider import Identity
from app.core.config import Settings
from app.main import create_app

ROOT = "/v1/admin/"
WRITE = {"X-Scholar-Client": "web", "Origin": "http://127.0.0.1:5173"}
LABEL = {"code": "TEST", "name": "Synthetic"}
ITEM = uuid4()


@pytest.fixture
def app():
    return create_app(Settings(app_env="test", _env_file=None))


@pytest.fixture
def client(app):
    app.dependency_overrides[admin.admin_connection] = lambda: object()
    with TestClient(app) as browser:
        yield browser


def test_all_admin_endpoints_require_sign_in_and_no_cache(app):
    with TestClient(app) as anon:
        spec = anon.get("/openapi.json").json()["paths"]
        endpoints = [(p, method) for p, ops in spec.items() if p.startswith(ROOT) for method in ops]
        assert len(endpoints) == 33
        for path, method in endpoints:
            assert method in {"post", "get", "patch"}
            assert spec[path][method]["security"]
            url = path.format(item_id=ITEM, version_id=ITEM, job_id=ITEM)
            result = anon.request(method, url, headers=WRITE)
            assert result.status_code == 401
            assert result.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("role", ["student", "reviewer", None])
def test_non_admin_cannot_read_or_mutate(app, role):
    conn = Mock()
    conn.scalar.side_effect = [True, role, True, role]
    engine = Mock()

    @contextmanager
    def begin():
        yield conn

    engine.begin = begin
    app.dependency_overrides[identity] = lambda: Identity(uuid4(), uuid4())
    with TestClient(app) as browser:
        app.state.db_engine = engine
        assert browser.get(ROOT + "audit").status_code == 403
        assert browser.post(ROOT + "branches", json=LABEL, headers=WRITE).status_code == 403
        conn.execute.assert_not_called()


def test_expired_session_blocks_reads(app):
    app.dependency_overrides[identity] = lambda: Identity(uuid4(), uuid4())

    @contextmanager
    def begin():
        yield Mock(scalar=Mock(return_value=False))

    with TestClient(app) as browser:
        app.state.db_engine = SimpleNamespace(begin=begin)
        assert browser.get(ROOT + "versions").status_code == 401


@pytest.mark.parametrize("headers", [{}, {**WRITE, "Origin": "https://untrusted.invalid"}])
def test_write_guard(client, headers):
    assert client.post(ROOT + "subjects", headers=headers, json=LABEL).status_code == 403


@pytest.mark.parametrize(
    ("method", "url", "data"),
    [
        ("post", "subjects", {**LABEL, "role": "admin"}),
        ("post", "branches", {**LABEL, "code": " "}),
        ("post", "semesters", {"number": True}),
        ("post", "semesters", {"number": 9}),
        ("post", "topics", {"unit_id": str(ITEM), "position": 0, "title": "Synthetic"}),
        ("post", "units", {"syllabus_version_id": str(ITEM), "number": 2, "title": "  "}),
        ("patch", f"versions/{ITEM}", {"revision": 1, "status": "published"}),
        ("patch", f"versions/{ITEM}", {"revision": 1, "document_version_id": None}),
        ("patch", f"subjects/{ITEM}", {"name": "Missing revision"}),
        ("patch", f"subjects/{ITEM}", {"revision": 1}),
        ("patch", f"branches/{ITEM}", {"revision": 1, "actor_id": str(ITEM)}),
        ("patch", f"topics/{ITEM}", {"title": "Synthetic", "revision": 1, "unit_id": str(ITEM)}),
        ("patch", f"units/{ITEM}", {"title": "Synthetic", "revision": 1, "number": 2}),
    ],
)
def test_invalid_input_is_redacted(client, method, url, data):
    response = client.request(method, ROOT + url, json=data, headers=WRITE)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request fields"}


@pytest.mark.parametrize("path", ["topics", "units", "versions?status=unknown", "audit?limit=150"])
def test_list_bounds_and_scope(client, path):
    assert client.get(ROOT + path).status_code == 422


def test_command_carries_only_edited_fields(client, monkeypatch):
    current = m.Label(id=ITEM, revision=2, **LABEL)
    monkeypatch.setattr(repo, "find", lambda *_: current)
    send = Mock(return_value=ITEM)
    monkeypatch.setattr(repo, "write", send)
    result = client.patch(
        ROOT + f"subjects/{ITEM}", json={"name": " Synthetic ", "revision": 1}, headers=WRITE
    )
    assert result.status_code == 200 and result.json()["revision"] == 2
    assert send.call_args.args[1:] == (repo.subjects, ITEM, 1, {"name": "Synthetic"})


def test_missing_row_does_not_write(client, monkeypatch):
    monkeypatch.setattr(repo, "find", lambda *_: None)
    send = Mock()
    monkeypatch.setattr(repo, "write", send)
    result = client.patch(
        ROOT + f"topics/{ITEM}", json={"title": "Synthetic", "revision": 1}, headers=WRITE
    )
    assert result.status_code == 404
    send.assert_not_called()


@pytest.mark.parametrize(
    ("state", "status"),
    [
        ("23505", 409),
        ("P0001", 409),
        ("23503", 409),
        ("42501", 403),
        ("22023", 422),
        ("55P03", 409),
    ],
)
def test_db_errors_are_sanitized(client, monkeypatch, state, status):
    original = Exception("private database error")
    original.sqlstate = state
    error = sa.exc.DBAPIError("private SQL", {}, original)
    monkeypatch.setattr(repo, "write", Mock(side_effect=error))
    response = client.post(ROOT + "branches", json=LABEL, headers=WRITE)
    assert response.status_code == status and "private" not in response.text


def test_admin_migration_has_no_raw_grants_or_role_assignment():
    output = StringIO()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"), output_buffer=output)
    command.upgrade(config, "0003_catalog:0004_admin", sql=True)
    sql = output.getvalue()
    assert sql.count("CREATE VIEW scholar.admin_") == 8
    assert sql.count("GRANT SELECT ON scholar.admin_") == 8
    assert sql.count("REVOKE ALL ON FUNCTION") == 2
    assert sql.count("SECURITY DEFINER SET search_path = ''") == 2
    assert "INSERT INTO scholar.audit_logs" in sql and "scholar.session_owner()" in sql
    assert "INSERT INTO scholar.user_roles" not in sql
    assert "GRANT INSERT" not in sql and "GRANT UPDATE" not in sql
    assert "DELETE FROM" not in sql and "storage_key" not in sql
