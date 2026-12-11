"""First-run setup. Protected by a one-time setup token; permanently disabled once initialization completes."""
from __future__ import annotations

import hmac
import logging
import os
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..core.db import SystemState, User
from ..core.errors import FlagshipError
from ..security import audit, tokens
from ..security.deps import Principal, client_of, get_db, set_session_cookie
from ..security.passwords import hash_password
from .schemas import SetupInitialize

log = logging.getLogger("flagship.setup")
router = APIRouter(prefix="/setup", tags=["setup"])
TOKEN_FILE = "setup-token"


def is_initialized(db: Session) -> bool:
    row = db.get(SystemState, "initialized")
    return bool(row and row.value == "1")


def ensure_setup_token(db: Session, data_dir: Path) -> str | None:
    """Create a setup token on first start. Written to <data_dir>/setup-token with 0600 permissions."""
    if is_initialized(db):
        return None
    raw = secrets.token_hex(4).upper()  # short enough to type: e.g. 3F9A1C2B
    row = db.get(SystemState, "setup_token_hash")
    if row is None:
        db.add(SystemState(key="setup_token_hash", value=tokens.hash_setup_token(raw)))
    else:
        row.value = tokens.hash_setup_token(raw)
    db.commit()
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / TOKEN_FILE
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(raw + "\n")
    log.warning("FLAGSHIP is not set up yet. Setup code: %s (also saved to %s)", raw, path)
    return raw


@router.get("/status")
def status(db: Session = Depends(get_db)):
    init = is_initialized(db)
    return {"initialized": init, "setup_token_required": not init,
            "steps": ["welcome", "purpose", "mode", "storage_or_server", "ai_provider", "credentials",
                      "connection_test", "privacy", "review", "done"]}


@router.post("/initialize")
def initialize(body: SetupInitialize, request: Request, response: Response, db: Session = Depends(get_db)):
    if is_initialized(db):
        raise FlagshipError("setup.already_initialized", 409)
    supplied = request.headers.get("x-setup-token", "").strip().upper()
    row = db.get(SystemState, "setup_token_hash")
    if not row or not supplied or not hmac.compare_digest(row.value, tokens.hash_setup_token(supplied)):
        audit.record(db, actor="anonymous", client=client_of(request), action="setup.initialize", outcome="denied")
        db.commit()
        raise FlagshipError("setup.invalid_token", 403)
    cfg = request.app.state.config
    admin = User(username=body.admin_username, password_hash=hash_password(body.admin_password), role="admin")
    db.add(admin)
    db.flush()
    principal = Principal(user=admin, token_id=0, client=client_of(request), device_id="default")
    svc = request.app.state.settings_service
    svc.apply(db, principal, scope="system", reason="initial setup", kind="setup",
              changes={"general.language": body.language, "general.ui_mode": body.ui_mode,
                       "ai_providers.enabled": body.ai_enabled,
                       "privacy.external_ai_sending": body.external_ai_sending},
              confirm=True)
    db.delete(row)
    db.add(SystemState(key="initialized", value="1"))
    if body.purpose:
        db.add(SystemState(key="purpose", value=body.purpose))
    raw, _ = tokens.issue(db, admin.id, name="setup", client=client_of(request), ttl_days=cfg.token_ttl_days)
    audit.record(db, actor=admin.username, client=client_of(request), action="setup.initialize",
                 detail={"language": body.language, "ui_mode": body.ui_mode})
    try:
        (cfg.data_dir / TOKEN_FILE).unlink(missing_ok=True)
    except OSError:
        pass
    if body.session_cookie:
        set_session_cookie(response, request, raw, cfg.token_ttl_days)
        return {"initialized": True, "username": admin.username, "token": None, "token_type": "cookie"}
    return {"initialized": True, "username": admin.username, "token": raw, "token_type": "bearer"}
