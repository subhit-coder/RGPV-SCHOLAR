"""Versioned Supabase Auth proxy and protected user endpoints."""

from collections import OrderedDict, deque
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.provider import Identity, SupabaseAuth, unauthorized, unavailable
from app.auth.repository import account_for
from app.auth.schemas import (
    Account,
    Email,
    Login,
    ProfileUpdate,
    Proof,
    Register,
    Reset,
    Session,
    Tokens,
)

router = APIRouter(prefix="/v1/auth", tags=["Authentication"])
COOKIE = "rgpv_refresh"
PATH = "/v1/auth"
bearer = HTTPBearer(auto_error=False)


class AuthAttempts:
    """Local per-process bound in addition to Supabase's own rate limits."""

    def __init__(self, message: str = "Too many authentication requests", *, limit: int = 20):
        self._message = message
        self._limit = limit
        self._events: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()

    def check(self, ip: str):
        with self._lock:
            now = monotonic()
            events = self._events.setdefault(ip, deque())
            self._events.move_to_end(ip)
            if len(self._events) > 4096:
                self._events.popitem(last=False)
            while events and events[0] <= now - 60:
                events.popleft()
            if len(events) >= self._limit:
                raise HTTPException(429, self._message, headers={"Retry-After": "60"})
            events.append(now)


def provider(request: Request) -> SupabaseAuth:
    service = request.app.state.auth
    if service is None:
        raise unavailable()
    return service


def write_guard(
    request: Request,
    client: Annotated[
        str | None, Header(alias="X-Scholar-Client", description="Set to web")
    ] = None,
) -> None:
    # A browser cannot send this header cross-origin without an approved preflight.
    origin = request.headers.get("origin")
    if client != "web" or (origin is not None and origin not in request.app.state.origins):
        raise HTTPException(403, "Untrusted client")
    request.app.state.attempts.check(request.client.host if request.client else "unknown")


def access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    if credentials is None:
        raise unauthorized()
    return credentials.credentials


Auth = Annotated[SupabaseAuth, Depends(provider)]
Token = Annotated[str, Depends(access_token)]
guarded = [Depends(write_guard)]


def identity(token: Token, auth: Auth) -> Identity:
    return auth.verify(token)


User = Annotated[Identity, Depends(identity)]


def current_account(request: Request, user: User) -> Account:
    return account_for(request.app.state.db_engine, user)


Me = Annotated[Account, Depends(current_account)]


def require_roles(*allowed: str):
    def check(account: Me) -> Account:
        if not set(allowed).intersection(account.roles):
            raise HTTPException(403, "Insufficient role")
        return account

    return check


def deliver(request: Request, response: Response, session: Session) -> Tokens:
    response.set_cookie(
        COOKIE,
        session.refresh_token.get_secret_value(),
        httponly=True,
        secure=request.app.state.secure_cookie,
        samesite="strict",
        path=PATH,
    )
    return Tokens(access_token=session.access_token, expires_in=session.expires_in)


@router.get("/email-link")
def email_link(auth: Auth) -> dict[str, str]:
    """Public endpoint for matching pasted email links to this project's Auth service."""
    return {"verification_url": f"{auth.issuer}/verify"}


@router.post("/register", status_code=202, dependencies=guarded)
def register(data: Register, auth: Auth) -> dict[str, str]:
    auth.request(
        "/signup", {"email": str(data.email), "password": data.password.get_secret_value()}
    )
    return {"status": "check_email"}


@router.post("/verify", dependencies=guarded)
def verify_email(data: Proof, request: Request, response: Response, auth: Auth) -> Tokens:
    return deliver(request, response, auth.session("/verify", data.payload("signup")))


@router.post("/login", dependencies=guarded)
def login(data: Login, request: Request, response: Response, auth: Auth) -> Tokens:
    session = auth.session(
        "/token?grant_type=password",
        {"email": str(data.email), "password": data.password.get_secret_value()},
    )
    return deliver(request, response, session)


@router.post("/refresh", dependencies=guarded)
def refresh(request: Request, response: Response, auth: Auth) -> Tokens:
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 4096:
        raise unauthorized()
    session = auth.session("/token?grant_type=refresh_token", {"refresh_token": token})
    return deliver(request, response, session)


@router.post("/logout", status_code=204, dependencies=guarded)
def logout(request: Request, response: Response, token: Token, auth: Auth) -> None:
    auth.verify(token)
    auth.request("/logout?scope=local", bearer=token)
    response.delete_cookie(
        COOKIE, path=PATH, secure=request.app.state.secure_cookie, httponly=True, samesite="strict"
    )


@router.post("/forgot-password", status_code=202, dependencies=guarded)
def forgot_password(data: Email, auth: Auth) -> dict[str, str]:
    auth.request("/recover", {"email": str(data.email)})
    return {"status": "check_email"}


@router.post("/reset-password", status_code=204, dependencies=guarded)
def reset_password(data: Reset, auth: Auth, request: Request, response: Response) -> None:
    session = auth.session("/verify", data.payload("recovery"))
    try:
        auth.request(
            "/user",
            {"password": data.new_password.get_secret_value()},
            bearer=session.access_token,
            method="PUT",
        )
    except HTTPException:
        # A rejected update should end just the temporary recovery session.
        auth.request("/logout?scope=local", bearer=session.access_token)
        raise
    auth.request("/logout?scope=global", bearer=session.access_token)
    response.delete_cookie(
        COOKIE, path=PATH, secure=request.app.state.secure_cookie, httponly=True, samesite="strict"
    )


@router.get("/me")
def me(account: Me) -> Account:
    return account


@router.patch("/me", dependencies=guarded)
def edit_profile(data: ProfileUpdate, request: Request, user: User) -> Account:
    return account_for(request.app.state.db_engine, user, data)


@router.get("/access/reviewer", dependencies=[Depends(require_roles("reviewer", "admin"))])
def reviewer_access() -> dict[str, bool]:
    return {"allowed": True}


@router.get("/access/admin", dependencies=[Depends(require_roles("admin"))])
def admin_access() -> dict[str, bool]:
    return {"allowed": True}
