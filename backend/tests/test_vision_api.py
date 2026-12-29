"""Multipart admission, lifetime and protected solve operations at the HTTP boundary."""

from contextlib import contextmanager
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette import formparsers

from app.api import vision
from app.api.auth import current_account, identity
from app.auth.provider import Identity
from app.auth.schemas import Account
from app.core.config import Settings
from app.main import create_app
from app.routing.schemas import Result
from app.vision import worker
from app.vision.schemas import Recognition

USER = Identity(uuid4(), uuid4())
HEADERS = {"X-Scholar-Client": "web"}
UPLOAD = "/v1/uploads/images"
SOLVE = "/v1/vision/solve"
FILE = ("pic.png", b"\x89PNG\r\n\x1a\nsynthetic", "image/png")
SCOPE = dict(
    branch_id=str(uuid4()), semester=5, subject_id=str(uuid4()), syllabus_version_id=str(uuid4())
)


@pytest.fixture
def api(monkeypatch):
    app = create_app(Settings(_env_file=None, app_env="test"))
    app.dependency_overrides[identity] = lambda: USER
    app.dependency_overrides[current_account] = lambda: Account(
        id=USER.user_id, display_name=None, language="en", roles=["student"]
    )
    parser = Mock(return_value=Recognition(kind="text", text="Private student question"))
    monkeypatch.setattr(worker, "read_image", parser)
    with TestClient(app) as client:
        yield app, client, parser


def upload(client, headers=HEADERS):
    return client.post(UPLOAD, headers=headers, files={"image": FILE})


def test_auth_and_origin_before_decode(api):
    app, client, parse = api
    assert upload(client, {}).status_code == 403
    assert upload(client, HEADERS | {"Origin": "https://bad.invalid"}).status_code == 403
    app.dependency_overrides.clear()
    assert upload(client).status_code == 401
    assert client.post(SOLVE, json={}, headers=HEADERS).status_code == 401
    parse.assert_not_called()


def test_declared_and_streaming_limits(api):
    _, client, parse = api
    assert client.post(UPLOAD, content=b"hello", headers=HEADERS).status_code == 415
    headers = HEADERS | {"Content-Type": "multipart/form-data; boundary=test"}
    for length, expected in (("broken", 400), (str(vision.BODY_LIMIT + 1), 413)):
        res = client.post(UPLOAD, headers=headers | {"Content-Length": length}, content=b"bad")
        assert res.status_code == expected
    res = client.post(UPLOAD, headers=headers, content=iter([b"a" * (vision.BODY_LIMIT + 1)]))
    assert res.status_code == 413 and not parse.called


def test_invalid_forms(api):
    _, client, parse = api
    for files in (
        [("image", FILE), ("image", FILE)],
        [("other", FILE)],
        [("image", FILE), ("owner", (None, "test"))],
    ):
        assert client.post(UPLOAD, headers=HEADERS, files=files).status_code == 422
    res = client.post(UPLOAD, headers=HEADERS, files={"image": ("test.png", b"bad", "image/png")})
    assert res.status_code == 415
    assert not parse.called


def test_no_spool_and_close_on_incomplete_or_failed_upload(api, monkeypatch):
    _, client, parse = api
    opened = []
    original = formparsers.SpooledTemporaryFile

    def temporary(**kw):
        handle = original(**kw)
        opened.append(handle)
        return handle

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", temporary)
    files = {"image": (FILE[0], FILE[1] + b"0" * 1_500_000, FILE[2])}
    assert client.post(UPLOAD, headers=HEADERS, files=files).status_code == 201
    incomplete = (
        b'--test\r\nContent-Disposition: form-data; name="image"; filename="a.png"\r\n'
        b"Content-Type: image/png\r\n\r\n" + FILE[1]
    )
    headers = HEADERS | {"Content-Type": "multipart/form-data; boundary=test"}
    assert client.post(UPLOAD, headers=headers, content=incomplete).status_code == 422
    parse.side_effect = HTTPException(503, "unavailable")
    assert upload(client).status_code == 503
    assert len(opened) == 3 and all(f.closed and not f._rolled for f in opened)


def test_limit_busy_and_failure_release(api):
    app, client, parse = api
    for _ in range(2):
        assert app.state.image_slots.acquire(blocking=False)
    try:
        assert upload(client).status_code == 503
    finally:
        app.state.image_slots.release()
        app.state.image_slots.release()
    parse.side_effect = HTTPException(503, "unavailable")
    assert upload(client).status_code == 503
    parse.side_effect = None
    for _ in range(4):
        assert upload(client).status_code == 201
    assert upload(client).status_code == 429
    assert parse.call_count == 5


def test_preview_confirm_edit_and_no_cache(api, monkeypatch, caplog):
    _, client, parse = api
    res = upload(client)
    assert res.status_code == 201 and res.headers["cache-control"] == "no-store"
    token = res.json()["upload_token"]
    assert res.json()["status"] == "confirm"
    route = Mock(return_value=Result(route="missing_information", status="insufficient_evidence"))
    monkeypatch.setattr(vision, "route_query", route)
    body = SCOPE | dict(upload_token=token, question="What is a foreign key?", confirmed=True)
    for change, expected in (
        ({"confirmed": False}, 422),
        ({"upload_token": "invalid"}, 404),
        ({"image_url": "private-input"}, 422),
    ):
        out = client.post(SOLVE, headers=HEADERS, json=body | change)
        assert (
            out.status_code == expected
            and token not in out.text
            and "private-input" not in out.text
        )
    assert not route.called
    out = client.post(SOLVE, headers=HEADERS, json=body)
    assert out.status_code == 200 and out.headers["cache-control"] == "no-store"
    assert out.json()["method"] == "academic" and not out.json()["steps"]
    assert route.call_args.args[-1].question == body["question"]
    assert token not in caplog.text + out.text and "Private student question" not in caplog.text


def test_math_requires_live_scope_and_no_generation(api, monkeypatch):
    _, client, _ = api
    token = upload(client).json()["upload_token"]

    @contextmanager
    def connection(*args):
        yield Mock()

    monkeypatch.setattr(vision, "request_connection", connection)
    scope = Mock(return_value=SCOPE)
    monkeypatch.setattr(vision, "resolve", scope)
    generate = Mock()
    monkeypatch.setattr(vision, "route_query", generate)
    body = SCOPE | dict(question="2x + 3 = 11", confirmed=True, upload_token=token)
    response = client.post(SOLVE, headers=HEADERS, json=body)
    assert response.status_code == 200 and response.json()["conclusion"] == "x = 4"
    assert len(response.json()["steps"]) == 4
    scope.side_effect = HTTPException(404, "Selection unavailable")
    assert client.post(SOLVE, headers=HEADERS, json=body).status_code == 404
    generate.assert_not_called()
