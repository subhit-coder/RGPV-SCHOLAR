"""Local interactive development verification. Never print provider bodies or secrets."""

import argparse
from getpass import getpass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text

from app.auth.schemas import Email
from app.core.config import REPO_ROOT, Settings
from app.main import create_app


class CheckError(Exception):
    pass


def proof(value: str, email: str, issuer: str, purpose: str) -> dict[str, str]:
    """Extract only a token from the expected project's email. Never follow pasted URLs."""
    if value.isascii() and value.isdigit() and 6 <= len(value) <= 10:
        return {"token": value, "email": email}
    url = urlsplit(value)
    query = parse_qs(url.query)
    if (
        url.scheme != "https"
        or url.netloc != urlsplit(issuer).netloc
        or url.path != "/auth/v1/verify"
        or query.get("type") != [purpose]
    ):
        raise CheckError("Expected the original Supabase email link for this project or OTP.")
    token = query.get("token") or query.get("token_hash")
    if not token or len(token) != 1:
        raise CheckError("The email link is incomplete.")
    return {"token_hash": token[0]}


def password(prompt: str) -> str:
    while True:
        value = getpass(prompt, echo_char="*")
        if not 12 <= len(value) <= 256:
            print("Use 12 to 256 characters. Try again or press Ctrl+C to exit.")
        elif value != getpass("Repeat password: ", echo_char="*"):
            print("The passwords did not match. Try again.")
        else:
            return value


def read_proof(email: str, issuer: str, purpose: str) -> dict[str, str]:
    while True:
        value = getpass(f"Paste the original {purpose} email link or OTP (hidden): ").strip()
        try:
            return proof(value, email, issuer, purpose)
        except CheckError, ValueError:
            print("Invalid link format. Copy the original link without clicking, or press Ctrl+C.")


def run_email(client: TestClient, issuer: str, log: Path, *, login_only: bool = False) -> None:
    """Use a user-controlled test inbox. Only fixed check names and HTTP statuses are logged."""

    def record(message: str) -> None:
        print(message)
        with log.open("a", encoding="utf8") as report:
            report.write(message + "\n")

    def step(
        route: str,
        status: int,
        body: dict | None = None,
        token: str | None = None,
        method: str = "POST",
    ):
        headers = {"X-Scholar-Client": "web"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        result = client.request(method, "/v1/auth/" + route, json=body, headers=headers)
        record(f"{method} {route} HTTP {result.status_code}")
        if result.status_code != status:
            raise CheckError("Unexpected status. See docs/AUTH.md before retrying.")
        return result.json() if result.content else None

    if login_only:
        print("Existing test account login. Enter your confirmed email and signup password.")
        mode = "L"
    else:
        print("Use only a development inbox you control. This leaves a real student account.")
        print("N = signup, V = resume confirmation, L = existing login, R = resume recovery")
        mode = input("Choose N/V/L/R or press Enter to cancel: ").strip().upper()
        while mode and mode not in {"N", "V", "L", "R"}:
            mode = input("Type one letter N, V, L or R: ").strip().upper()
        if not mode:
            raise CheckError("Cancelled before sending requests.")
    record("Waiting for account input.")
    while True:
        try:
            email = str(Email(email=getpass("Test email (masked): ", echo_char="*").strip()).email)
            break
        except ValidationError:
            print("Invalid email format. Try again.")
    if mode != "R":
        record("Waiting for test password.")
        if mode == "L":
            initial = getpass("Existing test password: ", echo_char="*")
        else:
            initial = password("Test password (12+ characters, hidden): ")
        credentials = {"email": email, "password": initial}
        if mode == "N":
            step("register", 202, credentials)
        if mode in {"N", "V"}:
            session = step("verify", 200, read_proof(email, issuer, "signup"))
            step("logout", 204, token=session["access_token"])
        step("login", 200, credentials)
        refreshed = step("refresh", 200)["access_token"]
        profile = step("me", 200, token=refreshed, method="GET")
        if profile["roles"] != ["student"]:
            raise CheckError("Use a dedicated student account.")
        step("access/admin", 403, token=refreshed, method="GET")
        step("logout", 204, token=refreshed)
        step("me", 401, token=refreshed, method="GET")
        record("Login, refresh, profile, admin denial and logout verified.")
        if input("Send a recovery email to this same test account? Type YES: ").strip() != "YES":
            return
        step("forgot-password", 202, {"email": email})
    data = read_proof(email, issuer, "recovery")
    new = password("New and different test password: ")
    step("reset-password", 204, {**data, "new_password": new})
    session = step("login", 200, {"email": email, "password": new})
    step("logout", 204, token=session["access_token"])
    record("Password recovery and new login verified.")


def main() -> int:
    parser = argparse.ArgumentParser()
    flow = parser.add_mutually_exclusive_group()
    flow.add_argument("--email", action="store_true")
    flow.add_argument("--login", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    if settings.app_env != "development" or not settings.auth_url:
        raise CheckError("Expected development settings.")
    app = create_app(settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        with app.state.db_engine.begin() as conn:
            if not conn.scalar(
                text("SELECT current_user = 'scholar_api' AND scholar.session_owner() IS NULL")
            ):
                raise CheckError("Expected restricted session.")
        if client.get("/v1/auth/me").status_code != 401:
            raise CheckError("Anonymous access check failed.")
        if not any(k.algorithm_name == "ES256" for k in app.state.auth.keys.get_signing_keys()):
            raise CheckError("Expected an ES256 signing key.")
        print("Restricted login, anonymous denial and project JWKS verified.")
        if settings.supabase_publishable_key is None:
            raise CheckError("Run AuthSetup to configure the publishable key.")
        data = app.state.auth.request("/settings", method="GET")
        if (
            data.get("disable_signup")
            or data.get("mailer_autoconfirm")
            or not data.get("external", {}).get("email")
        ):
            raise CheckError("Enable email signup and Confirm email in Supabase Auth.")
        print("Publishable key and email confirmation configuration verified.")
        if args.email or args.login:
            log = REPO_ROOT / ".tools" / ("auth-login.log" if args.login else "auth-smoke.log")
            log.parent.mkdir(exist_ok=True)
            log.write_text("Development Auth verification started.\n", encoding="utf8")
            try:
                run_email(client, settings.auth_url, log, login_only=args.login)
            except BaseException as exc:
                with log.open("a", encoding="utf8") as report:
                    report.write(f"Stopped ({type(exc).__name__}).\n")
                raise
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(exc)
        raise SystemExit(1) from None
    except KeyboardInterrupt, EOFError:
        print("Interactive test stopped.")
        raise SystemExit(1) from None
    except Exception as exc:
        print(f"Check stopped ({type(exc).__name__}). Credentials and response bodies withheld.")
        raise SystemExit(1) from None
