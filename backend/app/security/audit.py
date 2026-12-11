from __future__ import annotations

from sqlalchemy.orm import Session

from ..core.db import AuditLog


def record(db: Session, *, actor: str, client: str, action: str, target: str = "",
           outcome: str = "success", detail: dict | None = None) -> None:
    db.add(AuditLog(actor=actor, client=client, action=action, target=target, outcome=outcome, detail=detail or {}))
