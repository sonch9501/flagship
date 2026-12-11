from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..core.db import ApiToken, User
from ..core.errors import FlagshipError
from ..security import audit, tokens
from ..security.deps import (Principal, clear_session_cookie, client_of, current_principal, get_db,
                             set_session_cookie)
from ..security.passwords import verify_password
from .schemas import LoginRequest
from .setup import is_initialized

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    if not is_initialized(db):
        raise FlagshipError("setup.required", 409)
    user = db.query(User).filter_by(username=body.username).one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        audit.record(db, actor=body.username[:64], client=client_of(request), action="auth.login", outcome="denied")
        db.commit()
        raise FlagshipError("auth.invalid_credentials", 401)
    ttl = request.app.state.settings_service.resolve_system_value(db, "api_mcp.token_ttl_days")
    raw, row = tokens.issue(db, user.id, name=body.token_name, client=client_of(request), ttl_days=int(ttl))
    audit.record(db, actor=user.username, client=client_of(request), action="auth.login")
    if body.session_cookie:
        set_session_cookie(response, request, raw, int(ttl))
        raw = None
    return {"token": raw, "token_type": "cookie" if raw is None else "bearer", "expires_at": row.expires_at.isoformat(),
            "user": {"username": user.username, "role": user.role}}


@router.post("/logout")
def logout(response: Response, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    row = db.get(ApiToken, p.token_id)
    if row:
        row.revoked = True
    audit.record(db, actor=p.name, client=p.client, action="auth.logout")
    clear_session_cookie(response)
    return {"logged_out": True}


@router.get("/me")
def me(p: Principal = Depends(current_principal)):
    return {"username": p.user.username, "role": p.user.role, "client": p.client, "device": p.device_id}
