"""Opaque API tokens. Only SHA-256 hashes are stored."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy.orm import Session

from ..core.db import ApiToken, utcnow

PREFIX = "fsp_"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue(db: Session, user_id: int, *, name: str, client: str, ttl_days: int) -> tuple[str, ApiToken]:
    raw = PREFIX + secrets.token_urlsafe(32)
    row = ApiToken(user_id=user_id, token_hash=_hash(raw), name=name[:128], client=client[:16],
                   expires_at=utcnow() + timedelta(days=ttl_days))
    db.add(row)
    db.flush()
    return raw, row


def lookup(db: Session, raw: str) -> ApiToken | None:
    row = db.query(ApiToken).filter_by(token_hash=_hash(raw), revoked=False).one_or_none()
    if row is None:
        return None
    exp = row.expires_at
    if exp.tzinfo is None:  # sqlite drops tzinfo
        from datetime import timezone
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < utcnow():
        return None
    return row


def hash_setup_token(raw: str) -> str:
    return _hash("setup:" + raw)
