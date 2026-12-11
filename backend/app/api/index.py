"""Vector index status / rebuild."""
from __future__ import annotations

import threading

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..core.errors import FlagshipError
from ..security import audit
from ..security.deps import Principal, current_principal, get_db, require_admin

router = APIRouter(prefix="/index", tags=["index"])


class Rebuild(BaseModel):
    confirm: bool = False


@router.get("/status")
def status(request: Request, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    return request.app.state.indexer.status(db)


@router.post("/rebuild")
def rebuild(body: Rebuild, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require_admin)):
    if not body.confirm:
        raise FlagshipError("settings.confirmation_required", 409, detail={"reason": "the vector index is rebuilt from scratch"})
    audit.record(db, actor=p.name, client=p.client, action="index.rebuild")
    db.commit()
    request.app.state.indexer.reset()
    return {"rebuilding": True}


@router.post("/run")
def run_now(request: Request, p: Principal = Depends(require_admin)):
    """Index pending notes right away (synchronously when the background worker is not running)."""
    ix = request.app.state.indexer
    if ix.thread is None:
        return ix.run_once()
    ix.kick()
    return {"queued": True}
