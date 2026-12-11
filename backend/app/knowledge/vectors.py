"""Vector index on sqlite-vec + background indexer.

- chunks:        passages of each note (title prefixed) sized for the embedding model
- chunk_vec:     vec0 virtual table (cosine), rowid == chunks.id
- index_status:  per-note content hash + embedder signature → only changed notes are re-embedded
Changing the embedding provider/model changes the signature, which rebuilds the whole index automatically.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import text

from ..core.db import Chunk, IndexStatus, Note, SystemState
from ..intelligence.embeddings import EmbeddingError, LocalEmbedder, OllamaEmbedder, OpenRouterEmbedder
from ..integrations import ollama as ollama_api

log = logging.getLogger("flagship.index")
BATCH = 32


def content_hash(n: Note) -> str:
    return hashlib.sha256(f"{n.title}\n{n.body}".encode()).hexdigest()


def split(title: str, body: str, size: int, overlap: int) -> list[str]:
    """Paragraph-aware chunking. Each chunk is prefixed with the title for context."""
    size = max(80, size)
    overlap = max(0, min(overlap, size // 3))
    body = re.sub(r"\n{3,}", "\n\n", (body or "").strip())
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()] or [""]
    chunks, cur = [], ""
    for p in paras:
        while len(p) > size:  # very long paragraph: hard split on sentence end if possible
            cut = max(p.rfind("。", 0, size), p.rfind(". ", 0, size), p.rfind("\n", 0, size))
            cut = cut + 1 if cut > size // 2 else size
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(p[:cut])
            p = p[max(0, cut - overlap):]
        if len(cur) + len(p) + 1 > size and cur:
            chunks.append(cur)
            cur = (cur[-overlap:] + "\n" if overlap else "") + p
        else:
            cur = f"{cur}\n{p}" if cur else p
    if cur or not chunks:
        chunks.append(cur)
    head = (title or "").strip()
    return [f"{head}\n{c}".strip() for c in chunks]


def _state(db, key: str, value: str | None = None) -> str | None:
    row = db.get(SystemState, key)
    if value is None:
        return row.value if row else None
    if row is None:
        db.add(SystemState(key=key, value=value))
    else:
        row.value = value
    return value


def _serialize(v: list[float]) -> bytes:
    import sqlite_vec
    return sqlite_vec.serialize_float32(v)


class Indexer:
    def __init__(self, app):
        self.app = app
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.running = False
        self.last_error: str | None = None
        self.last_error_detail: str | None = None
        self.last_run: datetime | None = None
        self.progress = {"done": 0, "total": 0}

    # ---------- configuration ----------
    def settings(self, db) -> dict:
        get = lambda k: self.app.state.settings_service.resolve_system_value(db, k)  # noqa: E731
        return {"enabled": bool(get("search.semantic")), "provider": get("search.embedding_provider"),
                "local_model": get("search.embedding_model_local"), "ollama_model": get("search.embedding_model_ollama"),
                "openrouter_model": get("search.embedding_model_openrouter"), "chunk_size": int(get("rag.chunk_size")),
                "chunk_overlap": int(get("rag.chunk_overlap")), "sending": get("privacy.external_ai_sending"),
                "top_k": int(get("rag.top_k"))}

    def embedder(self, db, s: dict | None = None):
        override = getattr(self.app.state, "embedder_override", None)
        if override is not None:
            return override
        s = s or self.settings(db)
        from ..core.db import Provider
        timeout = float(self.app.state.settings_service.resolve_system_value(db, "network.timeout_sec"))
        if s["provider"] == "ollama":
            pr = db.query(Provider).filter_by(kind="ollama", enabled=True).first()
            return OllamaEmbedder(s["ollama_model"], pr.base_url if pr else ollama_api.OLLAMA_BASE, timeout,
                                  getattr(self.app.state, "http_transport", None))
        if s["provider"] == "openrouter":
            if s["sending"] == "disabled":
                raise EmbeddingError("index.external_blocked")
            pr = db.query(Provider).filter_by(kind="openrouter", enabled=True).first()
            if pr is None:
                raise EmbeddingError("index.no_provider")
            key = self.app.state.vault.decrypt(pr.api_key_enc)
            if not key:
                raise EmbeddingError("provider.key_unreadable")
            from ..api.providers import net_settings
            return OpenRouterEmbedder(s["openrouter_model"], pr.base_url, key, net_settings(self.app, db))
        return LocalEmbedder(s["local_model"], self.app.state.config.data_dir / "models")

    # ---------- lifecycle ----------
    def start(self) -> None:
        if self.thread is None:
            self.thread = threading.Thread(target=self._loop, name="flagship-indexer", daemon=True)
            self.thread.start()

    def shutdown(self) -> None:
        self.stop.set()
        self.wake.set()

    def kick(self) -> None:
        self.wake.set()

    def _loop(self) -> None:
        while not self.stop.is_set():
            try:
                self.run_once()
            except Exception:  # noqa: BLE001
                log.exception("indexer pass failed")
            if self.wake.wait(30):
                time.sleep(1.5)  # debounce bursts of edits (autosave) and let the request commit
            self.wake.clear()

    # ---------- work ----------
    def _ensure_table(self, db, dims: int) -> None:
        cur = _state(db, "vec_dims")
        if cur and int(cur) == dims:
            return
        db.execute(text("DROP TABLE IF EXISTS chunk_vec"))
        db.execute(text(f"CREATE VIRTUAL TABLE chunk_vec USING vec0(embedding float[{dims}] distance_metric=cosine)"))
        db.query(Chunk).delete()
        db.query(IndexStatus).delete()
        _state(db, "vec_dims", str(dims))
        db.commit()

    def _remove(self, db, note_ids: list[int]) -> None:
        if not note_ids:
            return
        ids = [c.id for c in db.query(Chunk.id).filter(Chunk.note_id.in_(note_ids))]
        if ids and _state(db, "vec_dims"):
            db.execute(text(f"DELETE FROM chunk_vec WHERE rowid IN ({','.join(str(int(i)) for i in ids)})"))
        db.query(Chunk).filter(Chunk.note_id.in_(note_ids)).delete(synchronize_session="fetch")
        db.query(IndexStatus).filter(IndexStatus.note_id.in_(note_ids)).delete(synchronize_session="fetch")

    def reset(self) -> None:
        with self.app.state.sessionmaker() as db:
            db.execute(text("DROP TABLE IF EXISTS chunk_vec"))
            db.query(Chunk).delete()
            db.query(IndexStatus).delete()
            for k in ("vec_dims", "vec_signature"):
                row = db.get(SystemState, k)
                if row:
                    db.delete(row)
            db.commit()
        self.last_error = None
        self.kick()

    def run_once(self) -> dict:
        engine = self.app.state.engine
        if not getattr(engine, "vec_available", False):
            self.last_error = "index.vec_unavailable"
            return {"skipped": "vec_unavailable"}
        with self.app.state.sessionmaker() as db:
            s = self.settings(db)
            if not s["enabled"]:
                return {"skipped": "disabled"}
            try:
                emb = self.embedder(db, s)
            except EmbeddingError as e:
                self.last_error, self.last_error_detail = e.code, e.detail
                return {"error": e.code}
            if _state(db, "vec_signature") != emb.signature:  # provider/model changed → rebuild everything
                db.execute(text("DROP TABLE IF EXISTS chunk_vec"))
                db.query(Chunk).delete()
                db.query(IndexStatus).delete()
                row = db.get(SystemState, "vec_dims")
                if row:
                    db.delete(row)
                _state(db, "vec_signature", emb.signature)
                db.commit()
            notes = {n.id: n for n in db.query(Note).filter(Note.deleted_at.is_(None))}
            status = {st.note_id: st for st in db.query(IndexStatus)}
            gone = [nid for nid in status if nid not in notes]
            self._remove(db, gone)
            db.commit()
            todo = [n for n in notes.values() if (st := status.get(n.id)) is None or st.content_hash != content_hash(n)]
            self.progress = {"done": len(notes) - len(todo), "total": len(notes)}
            if not todo:
                self.last_error = None
                self.last_run = datetime.now(timezone.utc)
                return {"indexed": 0}
            self.running = True
            size = min(s["chunk_size"], emb.max_chars)
            overlap = min(s["chunk_overlap"], size // 4)
            done = 0
            try:
                for n in sorted(todo, key=lambda x: x.updated_at, reverse=True):
                    if self.stop.is_set():
                        break
                    parts = split(n.title, n.body, size, overlap)
                    vecs = []
                    for i in range(0, len(parts), BATCH):
                        vecs += emb.embed(parts[i:i + BATCH])
                    self._ensure_table(db, len(vecs[0]))
                    self._remove(db, [n.id])
                    for i, (t, v) in enumerate(zip(parts, vecs)):
                        ch = Chunk(note_id=n.id, ord=i, text=t)
                        db.add(ch)
                        db.flush()
                        db.execute(text("INSERT INTO chunk_vec(rowid, embedding) VALUES (:id, :v)"),
                                   {"id": ch.id, "v": _serialize(v)})
                    db.merge(IndexStatus(note_id=n.id, content_hash=content_hash(n), signature=emb.signature,
                                         chunks=len(parts), indexed_at=datetime.now(timezone.utc)))
                    db.commit()
                    done += 1
                    self.progress["done"] += 1
                self.last_error = None
            except EmbeddingError as e:
                db.rollback()
                self.last_error, self.last_error_detail = e.code, e.detail
            finally:
                self.running = False
                self.last_run = datetime.now(timezone.utc)
            return {"indexed": done, "error": self.last_error}

    # ---------- query ----------
    def query(self, db, q: str, *, k: int, category: str | None = None) -> list[dict]:
        """Nearest passages, best one per note: [{note_id, distance, text}] ordered by similarity."""
        if not getattr(self.app.state.engine, "vec_available", False) or not _state(db, "vec_dims"):
            return []
        s = self.settings(db)
        if not s["enabled"]:
            return []
        emb = self.embedder(db, s)
        if _state(db, "vec_signature") != emb.signature:
            return []
        qv = emb.embed([q], query=True)[0]
        if len(qv) != int(_state(db, "vec_dims")):
            return []
        rows = db.execute(text(
            "SELECT c.note_id, v.distance, c.text FROM (SELECT rowid, distance FROM chunk_vec WHERE embedding MATCH :v AND k = :k) v "
            "JOIN chunks c ON c.id = v.rowid JOIN notes n ON n.id = c.note_id "
            "WHERE n.deleted_at IS NULL" + (" AND n.category = :cat" if category else "") + " ORDER BY v.distance"),
            {"v": _serialize(qv), "k": k * 4, **({"cat": category} if category else {})}).all()
        best: dict[int, dict] = {}
        for nid, dist, t in rows:
            if nid not in best:
                best[nid] = {"note_id": nid, "distance": float(dist), "text": t}
        return list(best.values())[:k]

    def signature(self, db) -> str | None:
        return _state(db, "vec_signature")

    def status(self, db) -> dict:
        s = self.settings(db)
        total = db.query(Note).filter(Note.deleted_at.is_(None)).count()
        sig = _state(db, "vec_signature")
        indexed = db.query(IndexStatus).filter(IndexStatus.signature == sig).count() if sig else 0
        model = {"local": s["local_model"], "ollama": s["ollama_model"], "openrouter": s["openrouter_model"]}[s["provider"]]
        return {"enabled": s["enabled"], "available": bool(getattr(self.app.state.engine, "vec_available", False)),
                "provider": s["provider"], "model": model, "signature": sig, "dims": int(_state(db, "vec_dims") or 0) or None,
                "total": total, "indexed": min(indexed, total), "pending": max(total - indexed, 0),
                "chunks": db.query(Chunk).count(), "running": self.running,
                "last_run": self.last_run.isoformat() if self.last_run else None, "last_error": self.last_error}
