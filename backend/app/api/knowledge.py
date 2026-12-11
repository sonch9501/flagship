"""Knowledge API: notes, imported documents, categories, full-text search, trash."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core.db import Note, User, utcnow
from ..core.errors import FlagshipError
from ..knowledge import extract, search
from ..security import audit
from ..security.deps import Principal, current_principal, get_db

router = APIRouter(tags=["knowledge"])


def _kick(request: Request) -> None:
    """Wake the vector indexer (it waits briefly, so the request's transaction is committed first)."""
    ix = getattr(request.app.state, "indexer", None)
    if ix is not None:
        ix.kick()
CATEGORY_RE = r"^[^\x00-\x1f/\\]{1,64}$"


class NoteIn(BaseModel):
    title: str = Field(default="", max_length=300)
    body: str = Field(default="", max_length=2_000_000)
    category: str | None = Field(default=None, pattern=CATEGORY_RE)
    tags: list[str] = Field(default_factory=list, max_length=32)


class NotePatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=2_000_000)
    category: str | None = Field(default=None, pattern=CATEGORY_RE)
    tags: list[str] | None = Field(default=None, max_length=32)
    base_updated_at: str | None = None  # optimistic concurrency


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def _iso(dt):
    return _aware(dt).isoformat() if dt else None


def _clean_tags(tags: list[str]) -> list[str]:
    out = []
    for t in tags:
        t = t.strip().lstrip("#")[:40]
        if t and t not in out:
            out.append(t)
    return out


_MD = __import__("re").compile(r"(?m)^\s{0,3}(#{1,6}\s+|>\s?|[-*+]\s+(\[[ xX]\]\s+)?|\d+\.\s+)|`{1,3}|\*\*|__")


def _excerpt(body: str, n: int = 140) -> str:
    s = " ".join(_MD.sub("", body).split())
    return s[:n] + ("…" if len(s) > n else "")


def _summary(n: Note, owners: dict[int, str]) -> dict:
    return {"id": n.id, "title": n.title, "excerpt": _excerpt(n.body), "category": n.category, "tags": n.tags or [],
            "kind": n.kind, "source_name": n.source_name, "owner": owners.get(n.owner_id, ""),
            "created_at": _iso(n.created_at), "updated_at": _iso(n.updated_at), "deleted_at": _iso(n.deleted_at),
            "chars": len(n.body)}


def _full(n: Note, owners: dict[int, str]) -> dict:
    return {**_summary(n, owners), "body": n.body, "source_mime": n.source_mime, "source_size": n.source_size,
            "has_file": bool(n.source_sha256)}


def _owners(db: Session) -> dict[int, str]:
    return {u.id: u.username for u in db.query(User)}


def _get(db: Session, note_id: int, *, include_deleted: bool = False) -> Note:
    n = db.get(Note, note_id)
    if n is None or (n.deleted_at is not None and not include_deleted):
        raise FlagshipError("not_found", 404)
    return n


def _can_edit(p: Principal, n: Note) -> None:
    if not (p.is_admin or n.owner_id == p.user.id):
        raise FlagshipError("auth.forbidden", 403)


def _default_category(request: Request, db: Session, p: Principal) -> str:
    return request.app.state.settings_service.resolve(db, p)["workspace.default_category"]["value"] or "inbox"


@router.get("/notes")
def list_notes(category: str | None = None, trash: bool = False, sort: Literal["updated", "created", "title"] = "updated",
               limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
               db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    q = db.query(Note).filter(Note.deleted_at.isnot(None) if trash else Note.deleted_at.is_(None))
    if category:
        q = q.filter(Note.category == category)
    total = q.count()
    order = {"updated": Note.updated_at.desc(), "created": Note.created_at.desc(), "title": Note.title.asc()}[sort]
    owners = _owners(db)
    return {"total": total, "items": [_summary(n, owners) for n in q.order_by(order).offset(offset).limit(limit)]}


@router.post("/notes", status_code=201)
def create_note(body: NoteIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    n = Note(title=body.title.strip(), body=body.body, category=body.category or _default_category(request, db, p),
             tags=_clean_tags(body.tags), owner_id=p.user.id)
    db.add(n)
    db.flush()
    audit.record(db, actor=p.name, client=p.client, action="note.create", target=f"note:{n.id}")
    _kick(request)
    return _full(n, _owners(db))


@router.get("/notes/{note_id}")
def get_note(note_id: int, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    return _full(_get(db, note_id, include_deleted=True), _owners(db))


@router.patch("/notes/{note_id}")
def update_note(note_id: int, body: NotePatch, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    n = _get(db, note_id)
    _can_edit(p, n)
    if body.base_updated_at and body.base_updated_at != _iso(n.updated_at):
        raise FlagshipError("note.conflict", 409, detail={"current_updated_at": _iso(n.updated_at)})
    changed = []
    for f in ("title", "body", "category"):
        v = getattr(body, f)
        if v is not None and v != getattr(n, f):
            setattr(n, f, v.strip() if f == "title" else v)
            changed.append(f)
    if body.tags is not None and _clean_tags(body.tags) != (n.tags or []):
        n.tags = _clean_tags(body.tags)
        changed.append("tags")
    if changed:
        n.updated_at = utcnow()
        audit.record(db, actor=p.name, client=p.client, action="note.update", target=f"note:{n.id}", detail={"fields": changed})
        _kick(request)
    db.flush()
    return _full(n, _owners(db))


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, request: Request, permanent: bool = False, confirm: bool = False,
                db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    n = _get(db, note_id, include_deleted=True)
    _can_edit(p, n)
    if permanent:
        if n.deleted_at is None or not confirm:
            raise FlagshipError("settings.confirmation_required", 409,
                                detail={"reason": "permanent delete requires the item in trash and confirm=true"})
        sha = n.source_sha256
        db.delete(n)
        db.flush()
        if sha and not db.query(Note).filter_by(source_sha256=sha).count():
            (request.app.state.config.data_dir / "files" / sha).unlink(missing_ok=True)
        audit.record(db, actor=p.name, client=p.client, action="note.purge", target=f"note:{note_id}")
        return {"deleted": True, "permanent": True}
    if n.deleted_at is None:
        n.deleted_at = utcnow()
        audit.record(db, actor=p.name, client=p.client, action="note.trash", target=f"note:{n.id}")
        _kick(request)
    return {"deleted": True, "permanent": False}


@router.post("/notes/{note_id}/restore")
def restore_note(note_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    n = _get(db, note_id, include_deleted=True)
    _can_edit(p, n)
    n.deleted_at = None
    audit.record(db, actor=p.name, client=p.client, action="note.restore", target=f"note:{n.id}")
    _kick(request)
    return _full(n, _owners(db))


@router.get("/notes/{note_id}/file")
def note_file(note_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    n = _get(db, note_id, include_deleted=True)
    path = request.app.state.config.data_dir / "files" / (n.source_sha256 or "-")
    if not n.source_sha256 or not path.exists():
        raise FlagshipError("not_found", 404)
    return FileResponse(path, media_type=n.source_mime or "application/octet-stream", filename=n.source_name)


@router.get("/categories")
def categories(db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    rows = (db.query(Note.category, func.count(Note.id)).filter(Note.deleted_at.is_(None))
            .group_by(Note.category).order_by(Note.category).all())
    trash = db.query(Note).filter(Note.deleted_at.isnot(None)).count()
    return {"items": [{"name": c, "count": k} for c, k in rows], "trash": trash}


@router.get("/search")
def search_notes(request: Request, q: str = Query(..., min_length=1, max_length=200), category: str | None = None,
                 mode: Literal["auto", "hybrid", "keyword", "semantic"] = "auto",
                 limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0),
                 db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    indexer = getattr(request.app.state, "indexer", None)
    want = "hybrid" if mode == "auto" else mode
    items, total, used = search.hybrid(db, q, indexer=indexer, category=category, limit=limit, offset=offset, mode=want)
    return {"q": q, "total": total, "items": items, "mode": used,
            "highlight": {"open": search.HL_OPEN, "close": search.HL_CLOSE}}



@router.post("/documents/import", status_code=201)
async def import_document(request: Request, file: UploadFile = File(...), category: str | None = Form(default=None),
                          db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    name = (file.filename or "document").replace("\\", "/").rsplit("/", 1)[-1][:300]
    data = await file.read(extract.MAX_BYTES + 1)
    try:
        mime, text_body = extract.extract(name, data)
    except extract.UnsupportedFile as e:
        raise FlagshipError("import.too_large" if str(e) == "too_large" else "import.unsupported", 422,
                            detail={"filename": name, "supported": sorted(extract.SUPPORTED)}) from None
    except Exception as e:  # noqa: BLE001 — corrupt PDF/DOCX
        raise FlagshipError("import.unreadable", 422, detail={"filename": name, "error": type(e).__name__}) from None
    if not text_body:
        raise FlagshipError("import.empty", 422, detail={"filename": name})
    if category is not None and not __import__("re").match(CATEGORY_RE, category):
        raise FlagshipError("request.invalid", 422)
    sha = hashlib.sha256(data).hexdigest()
    files = request.app.state.config.data_dir / "files"
    files.mkdir(parents=True, exist_ok=True)
    if not (files / sha).exists():
        (files / sha).write_bytes(data)
    title = name.rsplit(".", 1)[0]
    if name.lower().endswith((".md", ".markdown")):
        for line in text_body.splitlines():
            if line.startswith("# "):
                title = line[2:].strip()[:300]
                break
    n = Note(title=title, body=text_body, category=category or _default_category(request, db, p), tags=[],
             kind="document", source_name=name, source_mime=mime, source_size=len(data), source_sha256=sha,
             owner_id=p.user.id)
    db.add(n)
    db.flush()
    audit.record(db, actor=p.name, client=p.client, action="document.import", target=f"note:{n.id}",
                 detail={"filename": name, "bytes": len(data)})
    _kick(request)
    return _full(n, _owners(db))
