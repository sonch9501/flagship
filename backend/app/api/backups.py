"""Backup & restore API, plus knowledge export (Markdown)."""
from __future__ import annotations

import io
import json
import logging
import re
import tempfile
import zipfile
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from ..core import backup as bk
from ..core.db import Base, Note, User
from ..core.errors import FlagshipError
from ..knowledge import search
from ..security import audit
from ..security.deps import Principal, current_principal, get_db, require_admin

log = logging.getLogger("flagship.backup")
router = APIRouter(tags=["backup"])
PERIOD = {"daily": timedelta(days=1), "weekly": timedelta(days=7)}
MAX_UPLOAD = 2 * 1024 * 1024 * 1024


class BackupCreate(BaseModel):
    include_secrets: bool = True


class RestoreRequest(BaseModel):
    confirm: bool = False


def _paths(request: Request) -> bk.Paths:
    return bk.Paths(request.app.state.config.data_dir)


def _err(e: bk.BackupError):
    status = 404 if e.code == "not_found" else 422
    raise FlagshipError(e.code, status, detail=e.detail)


def _settings(request: Request, db: Session) -> dict:
    eff = request.app.state.settings_service.resolve_system_value
    return {k: eff(db, k) for k in ("backup.enabled", "backup.frequency", "backup.retention_days")}


@router.get("/backups")
def list_backups(request: Request, db: Session = Depends(get_db), p: Principal = Depends(require_admin)):
    paths = _paths(request)
    s = _settings(request, db)
    last = bk.last_auto(paths)
    next_due = (last + PERIOD[s["backup.frequency"]]).isoformat() if (last and s["backup.enabled"]) else None
    return {"items": bk.list_backups(paths), "schedule": {"enabled": s["backup.enabled"], "frequency": s["backup.frequency"],
            "retention_days": s["backup.retention_days"], "last_auto": last.isoformat() if last else None, "next_due": next_due},
            "location": str(paths.backups)}


@router.post("/backups", status_code=201)
def create_backup(body: BackupCreate, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require_admin)):
    db.commit()
    try:
        b = bk.create(_paths(request), kind="manual", include_secrets=body.include_secrets, actor=p.name)
    except bk.BackupError as e:
        _err(e)
    audit.record(db, actor=p.name, client=p.client, action="backup.create", target=b["id"],
                 detail={"includes_secrets": b["includes_secrets"], "size": b["size"]})
    return b


@router.get("/backups/{backup_id}/download")
def download_backup(backup_id: str, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require_admin)):
    try:
        path = bk.resolve(_paths(request), backup_id)
    except bk.BackupError as e:
        _err(e)
    audit.record(db, actor=p.name, client=p.client, action="backup.download", target=backup_id)
    return FileResponse(path, media_type="application/zip", filename=backup_id)


@router.delete("/backups/{backup_id}")
def delete_backup(backup_id: str, request: Request, confirm: bool = False, db: Session = Depends(get_db),
                  p: Principal = Depends(require_admin)):
    try:
        path = bk.resolve(_paths(request), backup_id)
    except bk.BackupError as e:
        _err(e)
    if not confirm:
        raise FlagshipError("settings.confirmation_required", 409, detail={"backup": backup_id})
    path.unlink()
    audit.record(db, actor=p.name, client=p.client, action="backup.delete", target=backup_id)
    return {"deleted": True}


@router.post("/backups/upload", status_code=201)
async def upload_backup(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db),
                        p: Principal = Depends(require_admin)):
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise FlagshipError("import.too_large", 422)
    try:
        b = bk.save_upload(_paths(request), data)
    except bk.BackupError as e:
        _err(e)
    audit.record(db, actor=p.name, client=p.client, action="backup.upload", target=b["id"])
    return b


@router.post("/backups/{backup_id}/verify")
def verify_backup(backup_id: str, request: Request, p: Principal = Depends(require_admin)):
    try:
        m = bk.verify(bk.resolve(_paths(request), backup_id))
    except bk.BackupError as e:
        _err(e)
    return {"ok": True, "manifest": {k: m[k] for k in ("created_at", "app_version", "kind", "counts", "includes_secrets") if k in m}}


@router.post("/backups/{backup_id}/restore")
def restore_backup(backup_id: str, body: RestoreRequest, request: Request, db: Session = Depends(get_db),
                   p: Principal = Depends(require_admin)):
    paths = _paths(request)
    try:
        archive = bk.resolve(paths, backup_id)
        bk.verify(archive)
    except bk.BackupError as e:
        _err(e)
    if not body.confirm:
        raise FlagshipError("settings.confirmation_required", 409,
                            detail={"reason": "restore replaces all current data; a safety backup is taken first"})
    actor, client = p.name, p.client
    db.commit()
    db.close()  # release our SQLite connection before overwriting the database
    app = request.app
    try:
        safety = bk.create(paths, kind="pre-restore", include_secrets=True, actor=actor)
        result = bk.restore(paths, archive, app.state.engine)
    except bk.BackupError as e:
        _err(e)
    Base.metadata.create_all(app.state.engine)  # older backups gain new tables
    search.install(app.state.engine)
    search.rebuild(app.state.engine)
    app.state.model_cache.clear()
    from ..security.vault import Vault
    app.state.vault = Vault(app.state.config.data_dir)
    app.state.settings_service.vault = app.state.vault
    with app.state.sessionmaker() as s2:
        audit.record(s2, actor=actor, client=client, action="backup.restore", target=backup_id,
                     detail={"safety_backup": safety["id"]})
        s2.commit()
    return {**result, "safety_backup": safety["id"], "relogin_required": True}


# ---------------- knowledge export ----------------

def _slug(s: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", s).strip().replace(" ", "_")
    return s[:60] or "untitled"


@router.get("/export/knowledge")
def export_knowledge(request: Request, include_trash: bool = False, db: Session = Depends(get_db),
                     p: Principal = Depends(current_principal)):
    """All notes as Markdown files (with front matter) in category folders, plus imported original files."""
    owners = {u.id: u.username for u in db.query(User)}
    q = db.query(Note)
    if not include_trash:
        q = q.filter(Note.deleted_at.is_(None))
    files_dir = request.app.state.config.data_dir / "files"
    tmp = tempfile.NamedTemporaryFile(prefix="flagship-export-", suffix=".zip", delete=False)
    count = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        index = []
        for n in q.order_by(Note.category, Note.id):
            folder = _slug(n.category if n.category != "inbox" else "受信箱")
            name = f"{folder}/{n.id:05d}-{_slug(n.title)}.md"
            fm = {"id": n.id, "title": n.title, "category": n.category, "tags": n.tags or [], "kind": n.kind,
                  "owner": owners.get(n.owner_id, ""), "created_at": n.created_at.isoformat(), "updated_at": n.updated_at.isoformat()}
            if n.source_name:
                fm["source_file"] = f"_files/{n.id:05d}-{_slug(n.source_name)}"
                src = files_dir / (n.source_sha256 or "-")
                if src.exists():
                    z.write(src, f"{folder}/{fm['source_file']}")
            body = "---\n" + "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fm.items()) + "\n---\n\n"
            z.writestr(name, body + (n.body or ""))
            index.append({"path": name, **fm})
            count += 1
        z.writestr("index.json", json.dumps(index, ensure_ascii=False, indent=2))
    tmp.close()
    audit.record(db, actor=p.name, client=p.client, action="knowledge.export", detail={"notes": count})
    return FileResponse(tmp.name, media_type="application/zip", filename="flagship-knowledge.zip",
                        background=BackgroundTask(lambda: Path(tmp.name).unlink(missing_ok=True)))


# ---------------- scheduler ----------------

def run_scheduled(app) -> dict | None:
    """Create an automatic backup when due and prune old ones. Safe to call repeatedly."""
    paths = bk.Paths(app.state.config.data_dir)
    with app.state.sessionmaker() as db:
        get = lambda k: app.state.settings_service.resolve_system_value(db, k)  # noqa: E731
        enabled, freq, keep = get("backup.enabled"), get("backup.frequency"), int(get("backup.retention_days"))
    if not enabled:
        return None
    last = bk.last_auto(paths)
    from datetime import datetime, timezone
    if last and datetime.now(timezone.utc) - last < PERIOD.get(freq, PERIOD["daily"]):
        return None
    state = app.state
    try:
        b = bk.create(paths, kind="auto", include_secrets=True, actor="scheduler")
        removed = bk.prune(paths, keep)
        state.backup_last_error = None
        with state.sessionmaker() as db:
            audit.record(db, actor="scheduler", client="api", action="backup.auto", target=b["id"], detail={"pruned": removed})
            db.commit()
        return b
    except Exception as e:  # noqa: BLE001
        log.exception("automatic backup failed")
        state.backup_last_error = type(e).__name__
        return None
