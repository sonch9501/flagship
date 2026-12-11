"""Backup / restore for the single-file deployment (SQLite + files + vault key).

Archive layout (zip):
  manifest.json   format, app version, created_at, kind, counts, sha256 of each member
  flagship.db     consistent snapshot taken with SQLite's online backup API (safe while running)
  files/<sha256>  original imported documents
  vault.key       only when include_secrets=True (lets restored API keys be decrypted)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .version import APP_VERSION

FORMAT = "flagship-backup"
FORMAT_VERSION = 1
NAME_RE = re.compile(r"^flagship-\d{8}-\d{6}-(manual|auto|pre-restore|uploaded)(-\d+)?\.zip$")


class BackupError(Exception):
    def __init__(self, code: str, detail: dict | None = None):
        super().__init__(code)
        self.code, self.detail = code, detail or {}


@dataclass
class Paths:
    data_dir: Path

    @property
    def db(self) -> Path:
        return self.data_dir / "flagship.db"

    @property
    def files(self) -> Path:
        return self.data_dir / "files"

    @property
    def vault(self) -> Path:
        return self.data_dir / "vault.key"

    @property
    def backups(self) -> Path:
        return self.data_dir / "backups"


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _counts(db_path: Path) -> dict:
    out = {}
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        for table, q in (("notes", "SELECT count(*) FROM notes WHERE deleted_at IS NULL"), ("users", "SELECT count(*) FROM users"),
                         ("providers", "SELECT count(*) FROM providers"), ("settings", "SELECT count(*) FROM setting_values")):
            try:
                out[table] = con.execute(q).fetchone()[0]
            except sqlite3.Error:
                out[table] = 0
    finally:
        con.close()
    return out


def create(paths: Paths, *, kind: str = "manual", include_secrets: bool = True, actor: str = "") -> dict:
    if not paths.db.exists():
        raise BackupError("backup.no_database")
    paths.backups.mkdir(parents=True, exist_ok=True)
    os.chmod(paths.backups, 0o700)
    stamp = _now().strftime("%Y%m%d-%H%M%S")
    name = f"flagship-{stamp}-{kind}.zip"
    i = 1
    while (paths.backups / name).exists():
        name = f"flagship-{stamp}-{kind}-{i}.zip"
        i += 1
    with tempfile.TemporaryDirectory(dir=paths.backups) as tmp:
        snap = Path(tmp) / "flagship.db"
        src = sqlite3.connect(paths.db)
        dst = sqlite3.connect(snap)
        try:
            src.backup(dst)  # consistent online snapshot
        finally:
            dst.close()
            src.close()
        ok = sqlite3.connect(snap).execute("PRAGMA integrity_check").fetchone()[0]
        if ok != "ok":
            raise BackupError("backup.integrity_failed", {"check": ok})
        members = {"flagship.db": snap}
        if paths.files.exists():
            for f in sorted(paths.files.iterdir()):
                if f.is_file() and re.fullmatch(r"[0-9a-f]{64}", f.name):
                    members[f"files/{f.name}"] = f
        if include_secrets and paths.vault.exists():
            members["vault.key"] = paths.vault
        manifest = {"format": FORMAT, "format_version": FORMAT_VERSION, "app_version": APP_VERSION,
                    "created_at": _now().isoformat(), "kind": kind, "actor": actor, "includes_secrets": "vault.key" in members,
                    "counts": {**_counts(snap), "files": sum(1 for k in members if k.startswith("files/"))},
                    "sha256": {k: _sha(v) for k, v in members.items()}}
        part = paths.backups / (name + ".part")
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh, zipfile.ZipFile(fh, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            for arc, path in members.items():
                z.write(path, arc)
        os.replace(part, paths.backups / name)
    return describe(paths.backups / name)


def read_manifest(archive: Path) -> dict:
    try:
        with zipfile.ZipFile(archive) as z:
            m = json.loads(z.read("manifest.json"))
    except (zipfile.BadZipFile, KeyError, ValueError, OSError):
        raise BackupError("backup.invalid") from None
    if m.get("format") != FORMAT or not isinstance(m.get("sha256"), dict) or "flagship.db" not in m["sha256"]:
        raise BackupError("backup.invalid")
    if int(m.get("format_version", 0)) > FORMAT_VERSION:
        raise BackupError("backup.too_new", {"format_version": m.get("format_version")})
    return m


def describe(archive: Path) -> dict:
    m = read_manifest(archive)
    return {"id": archive.name, "created_at": m["created_at"], "kind": m.get("kind", "manual"),
            "app_version": m.get("app_version"), "size": archive.stat().st_size, "counts": m.get("counts", {}),
            "includes_secrets": bool(m.get("includes_secrets")), "actor": m.get("actor", "")}


def list_backups(paths: Paths) -> list[dict]:
    if not paths.backups.exists():
        return []
    out = []
    for f in paths.backups.iterdir():
        if f.is_file() and NAME_RE.match(f.name):
            try:
                out.append(describe(f))
            except BackupError:
                out.append({"id": f.name, "invalid": True, "size": f.stat().st_size, "created_at": None, "kind": "unknown"})
    return sorted(out, key=lambda b: b["id"], reverse=True)


def resolve(paths: Paths, backup_id: str) -> Path:
    if not NAME_RE.match(backup_id):
        raise BackupError("not_found")
    p = paths.backups / backup_id
    if not p.is_file():
        raise BackupError("not_found")
    return p


def save_upload(paths: Paths, data: bytes) -> dict:
    paths.backups.mkdir(parents=True, exist_ok=True)
    name = f"flagship-{_now().strftime('%Y%m%d-%H%M%S')}-uploaded.zip"
    i = 1
    while (paths.backups / name).exists():
        name = name.replace(".zip", f"-{i}.zip") if i == 1 else re.sub(r"-\d+\.zip$", f"-{i}.zip", name)
        i += 1
    target = paths.backups / name
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    try:
        verify(target)
    except BackupError:
        target.unlink(missing_ok=True)
        raise
    return describe(target)


def verify(archive: Path) -> dict:
    """Check manifest, member hashes, zip-slip safety and the SQLite integrity of the snapshot."""
    m = read_manifest(archive)
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist()) - {"manifest.json"}
        if names != set(m["sha256"]):
            raise BackupError("backup.corrupted", {"reason": "member list mismatch"})
        for n in names:
            if n.startswith("/") or ".." in n.split("/") or not (n in ("flagship.db", "vault.key") or re.fullmatch(r"files/[0-9a-f]{64}", n)):
                raise BackupError("backup.corrupted", {"reason": "unexpected member", "name": n})
            h = hashlib.sha256()
            with z.open(n) as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != m["sha256"][n]:
                raise BackupError("backup.corrupted", {"reason": "checksum mismatch", "name": n})
        with tempfile.TemporaryDirectory() as tmp:
            z.extract("flagship.db", tmp)
            con = sqlite3.connect(Path(tmp) / "flagship.db")
            try:
                if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise BackupError("backup.corrupted", {"reason": "sqlite integrity"})
                tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not {"users", "setting_values"} <= tables:
                    raise BackupError("backup.corrupted", {"reason": "not a FLAGSHIP database"})
            finally:
                con.close()
    return m


def restore(paths: Paths, archive: Path, engine) -> dict:
    """Replace the live data with the archive's contents. Caller makes a pre-restore backup first."""
    m = verify(archive)
    with tempfile.TemporaryDirectory(dir=paths.data_dir) as tmp, zipfile.ZipFile(archive) as z:
        z.extractall(tmp, members=[n for n in m["sha256"]])
        t = Path(tmp)
        engine.dispose()
        src = sqlite3.connect(t / "flagship.db")
        dst = sqlite3.connect(paths.db)
        try:
            src.backup(dst)  # overwrite live DB in place, atomically from SQLite's point of view
        finally:
            dst.close()
            src.close()
        engine.dispose()
        paths.files.mkdir(parents=True, exist_ok=True)
        restored_files = 0
        if (t / "files").exists():
            for f in (t / "files").iterdir():
                target = paths.files / f.name
                if not target.exists():
                    shutil.copy2(f, target)
                    restored_files += 1
        if (t / "vault.key").exists():
            tmpkey = paths.data_dir / "vault.key.restoring"
            shutil.copy2(t / "vault.key", tmpkey)
            os.chmod(tmpkey, 0o600)
            os.replace(tmpkey, paths.vault)
    return {"restored": archive.name, "created_at": m["created_at"], "app_version": m.get("app_version"),
            "counts": m.get("counts", {}), "vault_restored": "vault.key" in m["sha256"], "files_copied": restored_files}


def prune(paths: Paths, retention_days: int) -> list[str]:
    """Delete automatic backups older than the retention period; always keep the newest one."""
    autos = [b for b in list_backups(paths) if b.get("kind") == "auto" and b.get("created_at")]
    if len(autos) <= 1:
        return []
    cutoff = _now() - timedelta(days=retention_days)
    removed = []
    for b in autos[1:]:
        if datetime.fromisoformat(b["created_at"]) < cutoff:
            (paths.backups / b["id"]).unlink(missing_ok=True)
            removed.append(b["id"])
    return removed


def last_auto(paths: Paths) -> datetime | None:
    autos = [b for b in list_backups(paths) if b.get("kind") == "auto" and b.get("created_at")]
    return datetime.fromisoformat(autos[0]["created_at"]) if autos else None


def last_any(paths: Paths) -> dict | None:
    items = [b for b in list_backups(paths) if b.get("created_at") and b.get("kind") != "uploaded"]
    return items[0] if items else None
