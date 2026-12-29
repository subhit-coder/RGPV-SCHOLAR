"""Offline tests with ephemeral signing keys and synthetic HTTP responses only."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import auth as routes
from app.auth import smoke
from app.auth.provider import SupabaseAuth
from app.auth.schemas import Account
from app.auth.smoke import CheckError, proof
from app.core.config import Settings
from app.main import create_app

ISSUER = "https://synthetic.supabase.co/auth/v1"
WRITE = {"X-Scholar-Client": "web", "Origin": "http://127.0.0.1:5173"}
LOGIN = {"email": "test@example.com", "password": "synthetic-only-test-password"}


@pytest.fixture()
def service(monkeypatch):
    auth = SupabaseAuth(ISSUER, "synthetic")
    private = ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setattr(
        auth.keys, "get_signing_key", lambda kid: SimpleNamespace(key=private.public_key())
    )
    uid = uuid4()

    def issue(**changes):
        now = int(time())
        payload = {
            "iss": ISSUER,
            "aud": "authenticated",
            "role": "authenticated",
            "sub": str(uid),
            "session_id": str(uuid4()),
            "iat": now,
            "exp": now + 60,
            "user_metadata": {"role": "admin"},
        } | changes
        return jwt.encode(payload, private, algorithm="ES256", headers={"kid": "fixture"})

    return auth, uid, issue


@pytest.fixture()
def client(service):
    app = create_app(Settings(app_env="test", _env_file=None))
    app.state.auth = service[0]
    with TestClient(app) as browser:
        yield browser


def bearer(token):
    return {"Authorization": "Bearer " + token}


def test_browser_verification_url_exposes_only_public_endpoint(client):
    response = client.get("/v1/auth/email-link")
    assert response.status_code == 200
    assert response.json() == {"verification_url": ISSUER + "/verify"}
    assert response.headers["cache-control"] == "no-store"


def test_verification_url_requires_configured_auth_service():
    with TestClient(create_app(Settings(app_env="test", _env_file=None))) as browser:
        assert browser.get("/v1/auth/email-link").status_code == 503


@pytest.mark.parametrize(
    "changes",
    [
        {"exp": 1},
        {"iss": "https://other.supabase.co/auth/v1"},
        {"aud": "wrong"},
        {"role": "service_role"},
        {"session_id": None},
        {"sub": "bad"},
        {"is_anonymous": True},
        {"iat": int(time()) + 3600},
    ],
)
def test_rejects_invalid_claims(client, service, changes):
    response = client.get("/v1/auth/me", headers=bearer(service[2](**changes)))
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_token_signature_and_missing_credentials(client, service):
    attacker = ec.generate_private_key(ec.SECP256R1())
    token = jwt.encode(
        {"sub": str(uuid4())}, attacker, algorithm="ES256", headers={"kid": "fixture"}
    )
    for headers in [{}, bearer("wrong"), bearer(token)]:
        assert client.get("/v1/auth/me", headers=headers).status_code == 401


@pytest.mark.parametrize(
    "role,reviewer,admin", [("student", 403, 403), ("reviewer", 200, 403), ("admin", 200, 200)]
)
def test_privileges_are_from_database_not_metadata(
    client, service, monkeypatch, role, reviewer, admin
):
    _, uid, issue = service

    def read(engine, identity, patch=None):
        assert identity.user_id == uid
        return Account(id=uid, display_name=None, language="en", roles=[role])

    monkeypatch.setattr(routes, "account_for", read)
    headers = bearer(issue())
    assert client.get("/v1/auth/me", headers=headers).json()["roles"] == [role]
    assert client.get("/v1/auth/access/reviewer", headers=headers).status_code == reviewer
    assert client.get("/v1/auth/access/admin", headers=headers).status_code == admin
    assert (
        client.patch("/v1/auth/me", headers=headers | WRITE, json={"roles": ["admin"]}).status_code
        == 422
    )
    assert (
        client.patch("/v1/auth/me", headers=headers | WRITE, json={"id": str(uuid4())}).status_code
        == 422
    )


def test_no_secrets_in_validation_or_errors(client, monkeypatch):
    secret = "test-private-value"
    res = client.post("/v1/auth/register", headers=WRITE, json={"password": secret})
    assert res.status_code == 422 and secret not in res.text
    monkeypatch.setattr(
        httpx2, "request", lambda *a, **k: httpx2.Response(400, json={"reason": secret})
    )
    failed = client.post("/v1/auth/login", headers=WRITE, json=LOGIN)
    assert failed.status_code == 401 and secret not in failed.text
    assert failed.headers["cache-control"] == "no-store"


def test_session_lifecycle_and_recovery(client, service, monkeypatch):
    calls = []
    issued = service[2]()

    def send(method, url, **kwargs):
        calls.append((method, url.replace(ISSUER, ""), kwargs["json"]))
        assert kwargs["headers"]["apikey"] == "synthetic"
        if "/token?" in url or url.endswith("/verify"):
            return httpx2.Response(
                200,
                json={
                    "access_token": issued,
                    "expires_in": 60,
                    "refresh_token": f"refresh-secret-{len(calls)}",
                    "user": {"untrusted": True},
                },
            )
        return httpx2.Response(200, json={})

    monkeypatch.setattr(httpx2, "request", send)

    def post(route, body=None, headers=WRITE):
        return client.post("/v1/auth/" + route, headers=headers, json=body)

    assert post("register", LOGIN).status_code == 202
    assert post("verify", {"token_hash": "k" * 32}).status_code == 200
    assert calls[-1][2]["type"] == "signup"
    response = post("login", LOGIN)
    assert response.status_code == 200
    assert "refresh-secret" not in response.text
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/v1/auth" in cookie
    assert post("refresh").status_code == 200
    assert calls[-1][2] == {"refresh_token": "refresh-secret-3"}
    assert client.cookies.get("rgpv_refresh") == "refresh-secret-4"
    assert post("logout", headers=WRITE | bearer(issued)).status_code == 204
    assert post("refresh").status_code == 401
    assert post("forgot-password", {"email": LOGIN["email"]}).status_code == 202
    assert (
        post(
            "reset-password",
            {"email": LOGIN["email"], "token": "12345678", "new_password": LOGIN["password"]},
        ).status_code
        == 204
    )
    assert calls[-3][2]["type"] == "recovery"
    assert calls[-2][:2] == ("PUT", "/user")
    assert calls[-1][1] == "/logout?scope=global"


def test_rejects_csrf_and_abuse(client):
    assert client.post("/v1/auth/refresh").status_code == 403
    assert (
        client.post(
            "/v1/auth/refresh", headers=WRITE | {"Origin": "https://evil.example"}
        ).status_code
        == 403
    )
    for _ in range(20):
        assert client.post("/v1/auth/refresh", headers=WRITE).status_code == 401
    assert client.post("/v1/auth/refresh", headers=WRITE).status_code == 429


@pytest.mark.parametrize(
    "code,status,detail",
    [
        ("email_address_not_authorized", 422, "email_delivery_restricted"),
        ("email_address_invalid", 422, "invalid_email"),
        ("weak_password", 422, "password_requirements"),
        ("signup_disabled", 503, "signup_unavailable"),
        ("email_provider_disabled", 503, "signup_unavailable"),
        ("over_email_send_rate_limit", 429, "Too many requests. Try again later."),
        ("user_already_exists", 202, None),
        ("email_exists", 202, None),
        ("unknown_error", 202, None),
    ],
)
def test_safe_signup_errors(monkeypatch, client, code, status, detail):
    upstream = httpx2.Response(400, json={"error_code": code, "msg": "private response"})
    monkeypatch.setattr(httpx2, "request", Mock(return_value=upstream))
    response = client.post("/v1/auth/register", json=LOGIN, headers=WRITE)
    assert response.status_code == status and response.json().get("detail") == detail
    assert "private response" not in response.text
    recovery = client.post(
        "/v1/auth/forgot-password", json={"email": LOGIN["email"]}, headers=WRITE
    )
    assert recovery.status_code == 202 and recovery.json() == {"status": "check_email"}


def test_unconfigured_provider_and_outage(monkeypatch, client):
    with TestClient(create_app(Settings(app_env="test", _env_file=None))) as empty:
        assert empty.post("/v1/auth/login", json=LOGIN, headers=WRITE).status_code == 503

    def timeout(*args, **kwargs):
        raise httpx2.ReadTimeout("sensitive upstream details")

    monkeypatch.setattr(httpx2, "request", timeout)
    response = client.post("/v1/auth/login", json=LOGIN, headers=WRITE)
    assert response.status_code == 503 and "sensitive" not in response.text


def test_link_parser_never_follows_untrusted_links():
    url = ISSUER + "/verify?type=signup&token=" + "s" * 40
    assert proof(url, "unused", ISSUER, "signup") == {"token_hash": "s" * 40}
    with pytest.raises(CheckError):
        proof(url, "unused", ISSUER, "recovery")
    with pytest.raises(CheckError):
        proof(url, "unused", "https://other.supabase.co/auth/v1", "signup")


def test_dev_owner_cannot_serve_and_secret_key_is_rejected():
    settings = Settings(
        _env_file=None,
        app_env="development",
        supabase_db_host="db.synthetic.supabase.co",
        supabase_db_user="postgres",
        supabase_db_password="test-only",
        supabase_db_ca=Path(__file__).resolve(),
    )
    with pytest.raises(ValueError, match="restricted"):
        create_app(settings)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, supabase_publishable_key="sb_secret_test")


def test_hosted_cookie_and_cors(service, monkeypatch):
    app = create_app(
        Settings(_env_file=None, app_env="production", web_origin="https://app.example.com")
    )
    app.state.auth = service[0]
    issued = service[2]()
    monkeypatch.setattr(
        httpx2,
        "request",
        lambda *args, **kwargs: httpx2.Response(
            200,
            json={
                "access_token": issued,
                "expires_in": 60,
                "refresh_token": "synthetic",
            },
        ),
    )
    origin = "https://app.example.com"
    with TestClient(app, base_url="https://api.example.com") as client:
        response = client.post("/v1/auth/login", headers=WRITE | {"Origin": origin}, json=LOGIN)
        assert response.status_code == 200
        assert "secure" in response.headers["set-cookie"].lower()
        assert response.headers["access-control-allow-origin"] == origin
        denied = client.options(
            "/v1/auth/login",
            headers={
                "Origin": "https://untrusted.example.com",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert "access-control-allow-origin" not in denied.headers


def test_profile_update_uses_verified_subject(client, service, monkeypatch):
    _, uid, issue = service

    def update(engine, identity, patch):
        assert uid == identity.user_id
        assert patch.model_dump(exclude_unset=True) == {"language": "hinglish"}
        return Account(id=uid, display_name=None, language="hinglish", roles=["student"])

    monkeypatch.setattr(routes, "account_for", update)
    response = client.patch(
        "/v1/auth/me", headers=WRITE | bearer(issue()), json={"language": "hinglish"}
    )
    assert response.status_code == 200 and response.json()["id"] == str(uid)


def test_interactive_helper_resumes_bad_input_and_redacts(monkeypatch):
    token = "synthetic-token"
    client = Mock(spec=TestClient)
    statuses = [202, 200, 204, 200, 200, 200, 403, 204, 401, 202, 204, 200, 204]
    client.request.side_effect = [
        httpx2.Response(code, json={"access_token": token, "roles": ["student"]})
        for code in statuses
    ]
    prompts = iter(["test@example.com", "N", "YES"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(prompts))
    secret = "test-long-password-98765"
    values = iter(
        [
            "bad-email",
            "test@example.com",
            "short",
            secret,
            "mismatch",
            secret,
            secret,
            "bad-link",
            "12345678",
            "87654321",
            secret + "new",
            secret + "new",
        ]
    )
    monkeypatch.setattr(smoke, "getpass", lambda prompt, **kw: next(values))
    with TemporaryDirectory() as temp:
        log = Path(temp) / "status.log"
        smoke.run_email(client, ISSUER, log)
        body = log.read_text()
    assert client.request.call_count == len(statuses)
    assert "Password recovery and new login verified." in body
    assert all(
        item not in body for item in ("test@example.com", secret, "12345678", "87654321", token)
    )


def test_confirmed_login_skips_signup_link_and_unsolicited_mail(monkeypatch):
    client = Mock(spec=TestClient)
    client.request.side_effect = [
        httpx2.Response(status, json={"access_token": "synthetic", "roles": ["student"]})
        for status in [200, 200, 200, 403, 204, 401]
    ]
    inputs = iter(["student@example.com", "synthetic-only-pass"])
    monkeypatch.setattr(smoke, "getpass", lambda *a, **kw: next(inputs))
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    with TemporaryDirectory() as temp:
        smoke.run_email(client, ISSUER, Path(temp) / "status.log", login_only=True)
    assert [call.args[1] for call in client.request.call_args_list] == [
        f"/v1/auth/{route}" for route in ("login", "refresh", "me", "access/admin", "logout", "me")
    ]
