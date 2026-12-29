"""Stateless Supabase Auth calls and project-specific ES256 verification."""

from dataclasses import dataclass
from uuid import UUID

import httpx2
import jwt
from fastapi import HTTPException
from jwt.exceptions import PyJWKClientConnectionError
from pydantic import ValidationError

from app.auth.schemas import Session


@dataclass(frozen=True)
class Identity:
    user_id: UUID
    session_id: UUID


def unauthorized() -> HTTPException:
    return HTTPException(
        401, "Invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"}
    )


def unavailable() -> HTTPException:
    return HTTPException(503, "Authentication service unavailable")


def check_signup_error(response: httpx2.Response) -> None:
    """Expose actionable signup failures without forwarding provider text or account status."""
    data = response.json() if response.content else {}
    code = response.headers.get("x-sb-error-code")
    if not code and isinstance(data, dict):
        code = data.get("error_code") or data.get("code")
    if not isinstance(code, str):
        return
    if code in {"over_email_send_rate_limit", "over_request_rate_limit"}:
        raise HTTPException(429, "Too many requests. Try again later.")
    if code in {"email_provider_disabled", "signup_disabled"}:
        raise HTTPException(503, "signup_unavailable")
    reasons = {
        "email_address_not_authorized": "email_delivery_restricted",
        "email_address_invalid": "invalid_email",
        "weak_password": "password_requirements",
    }
    if code in reasons:
        raise HTTPException(422, reasons[code])


class SupabaseAuth:
    def __init__(self, issuer: str, publishable_key: str | None):
        self.issuer = issuer
        self._key = publishable_key
        self.keys = jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json", timeout=6, lifespan=300)

    def verify(self, token: str) -> Identity:
        if not token or len(token) > 8192:
            raise unauthorized()
        try:
            header = jwt.get_unverified_header(token)
            if (
                header.get("alg") != "ES256"
                or not isinstance(header.get("kid"), str)
                or not header["kid"]
            ):
                raise unauthorized()
            key = self.keys.get_signing_key(header["kid"])
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["ES256"],
                audience="authenticated",
                issuer=self.issuer,
                options={"require": ["exp", "iat", "sub", "role", "session_id", "iss", "aud"]},
            )
            if claims["role"] != "authenticated" or claims.get("is_anonymous", False) is not False:
                raise unauthorized()
            return Identity(UUID(str(claims["sub"])), UUID(str(claims["session_id"])))
        except PyJWKClientConnectionError:
            raise unavailable() from None
        except jwt.PyJWTError, ValueError, TypeError, OverflowError:
            raise unauthorized() from None

    def request(
        self,
        path: str,
        body: dict | None = None,
        *,
        bearer: str | None = None,
        method: str = "POST",
    ) -> dict:
        if not self._key:
            raise unavailable()
        headers = {"apikey": self._key}
        if bearer:
            headers["Authorization"] = f"Bearer {bearer}"
        try:
            # Each call is isolated from other users' provider cookies.
            response = httpx2.request(
                method,
                self.issuer + path,
                headers=headers,
                json=body,
                follow_redirects=False,
                timeout=10,
                trust_env=False,
            )
            if response.status_code == 429:
                raise HTTPException(429, "Too many requests. Try again later.")
            if response.status_code >= 500 or response.is_redirect:
                raise unavailable()
            if response.is_error:
                if path in {"/signup", "/recover"} and response.status_code in {400, 422}:
                    if path == "/signup":
                        check_signup_error(response)
                    return {}
                if path == "/user" and response.status_code in {400, 422}:
                    raise HTTPException(422, "Password update rejected")
                raise unauthorized()
            data = response.json() if response.content else {}
            if not isinstance(data, dict):
                raise unavailable()
            return data
        except httpx2.HTTPError, ValueError:
            raise unavailable() from None

    def session(self, path: str, payload: dict) -> Session:
        try:
            session = Session.model_validate(self.request(path, payload))
        except ValidationError:
            raise unavailable() from None
        self.verify(session.access_token)
        return session
