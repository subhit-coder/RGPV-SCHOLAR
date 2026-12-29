"""Review contracts and privacy. Real state transitions run in the opt-in DB verifier."""

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import sqlalchemy as sa
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.admin import admin_connection
from app.api.auth import identity
from app.api.review import staff_connection
from app.auth.provider import Identity
from app.core.config import Settings
from app.main import create_app
from app.review import repository as repo
from app.review import schemas as m
from app.storage.client import StorageError

DOC = uuid4()
ROOT = "/v1/review/documents"
ITEM = f"{ROOT}/{DOC}"
RELEASE = f"/v1/admin/documents/{DOC}"
HEADER = {"X-Scholar-Client": "web"}
APPROVE = dict(
    review_revision=7, content_verified=True, rights_verified=True, evidence_reference="TEST-ONLY"
)
QUESTION = dict(number="1", page_number=1, approved_text="Synthetic text", unit_ids=[uuid4()])
PUBLISH = dict(
    review_revision=7, scope_verified=True, outline_token="a" * 64, syllabus_version_id=str(uuid4())
)


@pytest.fixture
def app():
    return create_app(Settings(app_env="test", _env_file=None))


@pytest.fixture
def client(app):
    app.dependency_overrides[staff_connection] = lambda: object()
    app.dependency_overrides[admin_connection] = lambda: object()
    with TestClient(app) as browser:
        yield browser


def test_all_review_routes_need_auth_and_prevent_caching(app):
    with TestClient(app) as browser:
        paths = app.openapi()["paths"]
        routes = [
            (p, meth) for p, methods in paths.items() if p.startswith(ROOT) for meth in methods
        ]
        assert len(routes) == 9
        for path, method in routes:
            assert paths[path][method]["security"]
            r = browser.request(method, path.format(version_id=DOC, page_number=1), headers=HEADER)
            assert r.status_code == 401
            assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/pages/0", dict(review_revision=1, checked=True)),
        ("/pages/501", dict(review_revision=1, checked=True)),
        ("/pages/1", dict(review_revision=True, checked=True)),
        ("/pages/1", dict(review_revision=0, checked=1)),
        ("/pages/1", dict(review_revision=0, checked=False)),
        ("/pages/1", dict(review_revision=0, checked=True, raw_text="private")),
        ("/pages/1", dict(review_revision=1, checked=True, corrected_text="\x00")),
        ("/pages/1", dict(review_revision=1, checked=True, corrected_text=" ")),
        ("/approve", {**APPROVE, "actor_id": str(uuid4())}),
        ("/approve", {**APPROVE, "rights_verified": "true"}),
        ("/approve", {**APPROVE, "rights_verified": False}),
        ("/approve", {**APPROVE, "content_verified": False}),
        ("/approve", {**APPROVE, "evidence_reference": "https://private.invalid/?secret"}),
        ("/approve", {**APPROVE, "review_revision": -1}),
        ("/approve", {**APPROVE, "publication_status": "published"}),
        ("/approve", {**APPROVE, "exam": {}}),
        ("/reject", {"review_revision": 0, "note": "  "}),
        ("/reopen", {"review_revision": 0, "note": "short"}),
    ],
)
def test_invalid_decisions_redacted(client, path, payload):
    result = client.post(ITEM + path, json=payload, headers=HEADER)
    assert result.status_code == 422
    assert result.json() == {"detail": "Invalid request fields"}


@pytest.mark.parametrize(
    "changes",
    [
        {"scope_verified": False},
        {"outline_token": "x" * 64},
        {"review_revision": None},
        {"syllabus_version_id": None},
        {"skip_checks": True},
    ],
)
def test_publication_requires_current_scope(client, changes):
    result = client.post(RELEASE + "/publish", headers=HEADER, json={**PUBLISH, **changes})
    assert result.status_code == 422


@pytest.mark.parametrize(
    "path",
    [
        ITEM + "/reject",
        ITEM + "/approve",
        RELEASE + "/withdraw",
        RELEASE + "/publish",
        ITEM + "/pages/1",
        ITEM + "/reopen",
    ],
)
def test_write_guard_required(client, path):
    assert client.post(path, json=APPROVE).status_code == 403
    assert (
        client.post(
            path, json=APPROVE, headers={**HEADER, "Origin": "https://untrusted.invalid"}
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "change",
    [
        {"marks": -1},
        {"marks": "NaN"},
        {"marks": "1.234"},
        {"unit_ids": []},
        {"unit_ids": [DOC, DOC]},
        {"page_number": 0},
        {"raw_excerpt": "\x00"},
        {"approved_text": " "},
    ],
)
def test_question_provenance_and_marks(change):
    with pytest.raises(ValidationError):
        m.Question.model_validate({**QUESTION, **change})


def test_exam_scope_unique_numbers_and_unknowns():
    data = dict(
        subject_id=uuid4(), exam_type="Test", session_label="Test session", questions=[QUESTION]
    )
    with pytest.raises(ValidationError):
        m.Approval(**APPROVE, exam=data)
    with pytest.raises(ValidationError):
        m.Exam.model_validate({**data, "questions": [QUESTION, QUESTION]})
    approved = m.Approval(**APPROVE, exam=data, syllabus_version_id=uuid4())
    assert approved.exam.session_date is None and approved.exam.questions[0].marks is None
    assert (
        "marks" not in approved.model_dump(mode="json", exclude_none=True)["exam"]["questions"][0]
    )


@pytest.mark.parametrize(
    ("state", "status"),
    [("42501", 403), ("P0001", 409), ("23503", 409), ("40001", 409), ("22023", 422)],
)
def test_errors_do_not_leak_vendor_details(state, status):
    conn = Mock()
    exc = Exception("private page text")
    exc.sqlstate = state
    conn.scalar.side_effect = sa.exc.DBAPIError("private", {}, exc)
    with pytest.raises(HTTPException) as error:
        repo.decide(conn, DOC, "approve", m.Approval(**APPROVE))
    assert error.value.status_code == status
    assert "private" not in str(error.value.detail)


def test_correction_bound_exactly_to_path_and_revision(monkeypatch):
    conn = Mock()
    conn.scalar.return_value = 31
    monkeypatch.setattr(repo, "one", lambda *a: SimpleNamespace(review_revision=31))
    body = m.PageDecision(
        checked=True, review_revision=7, corrected_text="Corrected line\nLine two"
    )
    repo.decide(conn, DOC, "page", body, 2)
    stmt, values = conn.scalar.call_args.args
    assert "Corrected line" not in str(stmt)
    assert values == dict(
        expected=7,
        doc=DOC,
        operation="page",
        fields=dict(checked=True, page_number=2, corrected_text="Corrected line\nLine two"),
    )
    conn.scalar.return_value = 42
    with pytest.raises(HTTPException) as exc:
        repo.decide(conn, DOC, "page", body, 2)
    assert exc.value.status_code == 503


@pytest.mark.parametrize(
    ("access", "status"), [(False, 403), (True, 200), ("missing", 404), ("unavailable", 503)]
)
def test_private_source_download_is_scoped(app, access, status):
    app.dependency_overrides[identity] = lambda: Identity(uuid4(), uuid4())
    conn = Mock()
    ticket = uuid4()
    conn.scalar.side_effect = [True, bool(access)]
    row = SimpleNamespace(ticket_id=ticket, sha256="a" * 64, byte_size=4)
    conn.execute.return_value.one_or_none.return_value = None if access == "missing" else row
    storage = Mock()
    storage.download.return_value = b"test"
    if access == "unavailable":
        storage.download.side_effect = StorageError("private")

    @contextmanager
    def begin():
        yield conn

    with TestClient(app) as browser:
        app.state.storage = storage
        app.state.db_engine = SimpleNamespace(begin=begin)
        result = browser.get(ITEM + "/source")
        assert result.status_code == status
        assert result.headers["cache-control"] == "no-store"
        if status == 200:
            assert result.content == b"test"
            assert result.headers["content-security-policy"] == "sandbox"
            assert "attachment" in result.headers["content-disposition"]
            storage.download.assert_called_once_with(ticket, row.sha256, 4)
        if status in {403, 404}:
            assert not storage.mock_calls
        assert "private" not in result.text
