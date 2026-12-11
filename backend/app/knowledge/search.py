"""Full-text search on SQLite FTS5 with the trigram tokenizer (works for Japanese without a morphological analyzer).

Trigram needs >= 3 characters per term; shorter terms (common in Japanese, e.g. 証明) fall back to LIKE.
"""
from __future__ import annotations

import re

from sqlalchemy import text
from sqlalchemy.engine import Engine

HL_OPEN, HL_CLOSE = "\u0002", "\u0003"  # highlight markers; clients render them, never raw HTML

DDL = [
    """CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
         title, body, tags, content='notes', content_rowid='id', tokenize='trigram')""",
    """CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON notes BEGIN
         INSERT INTO notes_fts(rowid, title, body, tags) VALUES (new.id, new.title, new.body, new.tags); END""",
    """CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON notes BEGIN
         INSERT INTO notes_fts(notes_fts, rowid, title, body, tags) VALUES ('delete', old.id, old.title, old.body, old.tags); END""",
    """CREATE TRIGGER IF NOT EXISTS notes_au AFTER UPDATE OF title, body, tags ON notes BEGIN
         INSERT INTO notes_fts(notes_fts, rowid, title, body, tags) VALUES ('delete', old.id, old.title, old.body, old.tags);
         INSERT INTO notes_fts(rowid, title, body, tags) VALUES (new.id, new.title, new.body, new.tags); END""",
]


def install(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as c:
        for stmt in DDL:
            c.exec_driver_sql(stmt)


def rebuild(engine: Engine) -> None:
    with engine.begin() as c:
        c.exec_driver_sql("INSERT INTO notes_fts(notes_fts) VALUES ('rebuild')")


def terms(q: str) -> list[str]:
    q = q.replace("　", " ")
    out = re.findall(r'"([^"]+)"|(\S+)', q)
    return [a or b for a, b in out if (a or b).strip()][:12]


def _like(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _snippet(body: str, ts: list[str], width: int = 90) -> str:
    low = body.lower()
    pos = min((p for t in ts if (p := low.find(t.lower())) >= 0), default=0)
    start = max(0, pos - width // 3)
    frag = body[start:start + width].replace("\n", " ")
    for t in sorted(ts, key=len, reverse=True):
        frag = re.sub(re.escape(t), lambda m: HL_OPEN + m.group(0) + HL_CLOSE, frag, flags=re.I)
    return ("…" if start else "") + frag + ("…" if start + width < len(body) else "")


def search(db, q: str, *, category: str | None, limit: int, offset: int = 0) -> tuple[list[dict], int]:
    ts = terms(q)
    if not ts:
        return [], 0
    long_t = [t for t in ts if len(t) >= 3]
    short_t = [t for t in ts if len(t) < 3]
    where, params = ["n.deleted_at IS NULL"], {}
    join = ""
    if long_t:
        join = "JOIN notes_fts f ON f.rowid = n.id"
        where.append("notes_fts MATCH :match")
        params["match"] = " AND ".join('"' + t.replace('"', '""') + '"' for t in long_t)
    for i, t in enumerate(short_t):
        where.append(f"(n.title LIKE :s{i} ESCAPE '\\' OR n.body LIKE :s{i} ESCAPE '\\' OR n.tags LIKE :s{i} ESCAPE '\\')")
        params[f"s{i}"] = _like(t)
    if category:
        where.append("n.category = :cat")
        params["cat"] = category
    order = "bm25(notes_fts, 10.0, 1.0, 4.0), n.updated_at DESC" if long_t else "n.updated_at DESC"
    base = f"FROM notes n {join} WHERE {' AND '.join(where)}"
    total = db.execute(text(f"SELECT count(*) {base}"), params).scalar() or 0
    rows = db.execute(text(f"SELECT n.id, n.title, n.body, n.category, n.tags, n.kind, n.source_name, n.updated_at "
                           f"{base} ORDER BY {order} LIMIT :lim OFFSET :off"),
                      {**params, "lim": limit, "off": offset}).mappings().all()
    out = []
    for r in rows:
        title = r["title"] or ""
        for t in sorted(ts, key=len, reverse=True):
            title = re.sub(re.escape(t), lambda m: HL_OPEN + m.group(0) + HL_CLOSE, title, flags=re.I)
        out.append({"id": r["id"], "title": r["title"], "title_highlight": title, "snippet": _snippet(r["body"] or "", ts),
                    "category": r["category"], "kind": r["kind"], "source_name": r["source_name"],
                    "updated_at": str(r["updated_at"])})
    return out, int(total)


RRF_K = 60
MIN_SIMILARITY = 0.30   # cosine; below this a passage is treated as unrelated
RELATIVE_BAND = 0.20    # also drop hits far below the best match
# Cosine scales differ by model. Measured on Japanese notes with paraphrased queries (scripts/eval_semantic.py):
# bge-m3 puts true matches at 0.49-0.63 and unrelated notes at 0.30-0.46.
CALIBRATION = {"bge-m3": (0.43, 0.06)}


def thresholds(signature: str | None) -> tuple[float, float]:
    """(absolute floor, relative band) for the model that built the index."""
    sig = (signature or "").lower()
    for name, values in CALIBRATION.items():
        if name in sig:
            return values
    return MIN_SIMILARITY, RELATIVE_BAND


def hybrid(db, q: str, *, indexer, category: str | None, limit: int, offset: int = 0, mode: str = "hybrid") -> tuple[list[dict], int, str]:
    """Reciprocal Rank Fusion of keyword (FTS5/BM25) and semantic (vector) rankings.

    Returns (items, total, effective_mode). Falls back to keyword search when no vector index is ready.
    """
    sem = []
    if mode in ("hybrid", "semantic") and indexer is not None:
        try:
            sem = indexer.query(db, q, k=max(limit + offset, 30), category=category)
        except Exception:  # noqa: BLE001 — embedding backend unavailable: degrade gracefully
            sem = []
        if sem:  # keep only genuinely close passages: absolute floor + relative to the best hit
            best = 1 - sem[0]["distance"]
            min_sim, band = thresholds(indexer.signature(db))
            floor = max(min_sim, best - band)
            sem = [h for h in sem if 1 - h["distance"] >= floor]
    if mode == "semantic" or (mode == "hybrid" and sem):
        kw, _ = ([], 0) if mode == "semantic" else search(db, q, category=category, limit=100, offset=0)
        scores: dict[int, float] = {}
        for rank, it in enumerate(kw):
            scores[it["id"]] = scores.get(it["id"], 0) + 1 / (RRF_K + rank + 1)
        for rank, it in enumerate(sem):
            scores[it["note_id"]] = scores.get(it["note_id"], 0) + 1 / (RRF_K + rank + 1)
        kw_by = {it["id"]: it for it in kw}
        sem_by = {it["note_id"]: it for it in sem}
        ordered = sorted(scores, key=lambda i: scores[i], reverse=True)
        total = len(ordered)
        page = ordered[offset:offset + limit]
        missing = [i for i in page if i not in kw_by]
        meta = {}
        if missing:
            rows = db.execute(text(f"SELECT id, title, category, kind, source_name, updated_at FROM notes WHERE id IN "
                                   f"({','.join(str(int(i)) for i in missing)})")).mappings().all()
            meta = {r["id"]: r for r in rows}
        out = []
        for i in page:
            if i in kw_by:
                it = dict(kw_by[i])
                it["match"] = "both" if i in sem_by else "keyword"
            else:
                r = meta.get(i)
                if r is None:
                    continue
                passage = sem_by[i]["text"].split("\n", 1)[-1].replace("\n", " ")
                it = {"id": i, "title": r["title"], "title_highlight": r["title"] or "",
                      "snippet": passage[:110] + ("…" if len(passage) > 110 else ""), "category": r["category"],
                      "kind": r["kind"], "source_name": r["source_name"], "updated_at": str(r["updated_at"]), "match": "semantic"}
            if i in sem_by:
                it["similarity"] = round(1 - sem_by[i]["distance"], 4)
            it["score"] = round(scores[i], 6)
            out.append(it)
        return out, total, mode
    items, total = search(db, q, category=category, limit=limit, offset=offset)
    for it in items:
        it["match"] = "keyword"
    return items, total, "keyword"
