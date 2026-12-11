"""Request dependencies: DB session, authenticated principal, client identification."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..core.db import User
from ..core.errors import FlagshipError
from . import tokens

CLIENTS = {"gui", "cli", "api", "tui"}
SESSION_COOKIE = "flagship_session"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def get_db(request: Request) -> Iterator[Session]:
    db = request.app.state.sessionmaker()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@dataclass
class Principal:
    user: User
    token_id: int
    client: str
    device_id: str

    @property
    def is_admin(self) -> bool:
        return self.user.role == "admin"

    @property
    def name(self) -> str:
        return self.user.username


def client_of(request: Request) -> str:
    c = (request.headers.get("x-flagship-client") or "api").lower()
    return c if c in CLIENTS else "api"


def current_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        raw = auth[7:].strip()
    else:
        # Browser session (GUI): HttpOnly + SameSite=Strict cookie. State-changing requests must also carry the
        # custom X-Flagship-Client header, which cross-site pages cannot send without a CORS preflight (CSRF guard).
        raw = request.cookies.get(SESSION_COOKIE, "")
        if raw and request.method in UNSAFE and not request.headers.get("x-flagship-client"):
            raise FlagshipError("auth.forbidden", 403)
    if not raw:
        raise FlagshipError("auth.required", 401)
    row = tokens.lookup(db, raw)
    if row is None:
        raise FlagshipError("auth.required", 401)
    user = db.get(User, row.user_id)
    if user is None:
        raise FlagshipError("auth.required", 401)
    device = (request.headers.get("x-flagship-device") or "default")[:64]
    return Principal(user=user, token_id=row.id, client=client_of(request), device_id=device)


def require_admin(p: Principal = Depends(current_principal)) -> Principal:
    if not p.is_admin:
        raise FlagshipError("auth.forbidden", 403)
    return p


def set_session_cookie(response, request: Request, token: str, ttl_days: int) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=ttl_days * 86400, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", path="/api")


def clear_session_cookie(response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/api")
