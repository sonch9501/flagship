import io
import json
import sqlite3
import zipfile
from datetime import datetime, timedelta, timezone

S = "/api/v1/settings"


# ---------- secret settings encrypted at rest ----------

def test_secret_setting_encrypted_at_rest(app, client, auth):
    client.patch(S, json={"scope": "system", "set": {"network.proxy_password": "p@ss w0rd!"}}, headers=auth)
    db = sqlite3.connect(app.state.config.data_dir / "flagship.db")
    raw = db.execute("SELECT value FROM setting_values WHERE key='network.proxy_password'").fetchone()[0]
    assert "p@ss" not in raw and "$enc" in raw
    with app.state.sessionmaker() as s:
        assert app.state.settings_service.secret_value(s, "network.proxy_password") == "p@ss w0rd!"


def test_legacy_plaintext_secret_is_migrated(app, client, auth):
    from app.core.db import SettingValue
    with app.state.sessionmaker() as s:
        s.add(SettingValue(scope="system", scope_id="", key="network.proxy_password", value="legacy-secret"))
        s.commit()
        assert app.state.settings_service.encrypt_legacy_secrets(s) == 1
        row = s.query(SettingValue).filter_by(key="network.proxy_password").one()
        assert "$enc" in row.value
        assert app.state.settings_service.secret_value(s, "network.proxy_password") == "legacy-secret"


def test_proxy_password_reaches_outbound_proxy_only_in_memory(app, client, auth):
    from app.api.providers import _net
    from app.security.deps import Principal
    from app.core.db import User
    client.patch(S, json={"scope": "system", "set": {"network.proxy_url": "http://proxy.local:3128"}}, headers=auth)
    client.patch(S, json={"scope": "system", "set": {"network.proxy_password": "s/cr@t"}}, headers=auth)

    class R:
        pass
    r = R(); r.app = app
    with app.state.sessionmaker() as s:
        p = Principal(user=s.query(User).first(), token_id=0, client="api", device_id="d")
        assert _net(r, s, p)["proxy"] == "http://:s%2Fcr%40t@proxy.local:3128"


# ---------- rollback ----------

def test_rollback_restores_previous_values(client, auth):
    client.patch(S, json={"set": {"appearance.theme": "light"}}, headers=auth)
    v = client.patch(S, json={"set": {"appearance.theme": "dark", "editor.autosave": False}}, headers=auth).json()["version"]
    dry = client.post(f"{S}/rollback", json={"version": v, "dry_run": True}, headers=auth).json()
    assert {d["key"] for d in dry["diff"]} == {"appearance.theme", "editor.autosave"}
    r = client.post(f"{S}/rollback", json={"version": v}, headers=auth)
    assert r.status_code == 200 and r.json()["rolled_back"] == v
    items = {i["key"]: i for i in client.get(S, headers=auth).json()["items"]}
    assert items["appearance.theme"]["value"] == "light" and items["editor.autosave"]["is_default"]
    hist = client.get(f"{S}/history", headers=auth).json()["items"]
    assert hist[0]["kind"] == "rollback" and hist[0]["reason"] == f"rollback of #{v}"


def test_rollback_dangerous_needs_confirm_and_skips_secrets(client, auth):
    v1 = client.patch(S, json={"scope": "system", "set": {"network.tls_verify": False}, "confirm": True}, headers=auth).json()["version"]
    client.patch(S, json={"scope": "system", "set": {"network.tls_verify": True}}, headers=auth)
    v3 = client.patch(S, json={"scope": "system", "set": {"network.proxy_password": "x-secret"}}, headers=auth).json()["version"]
    assert client.post(f"{S}/rollback", json={"version": v3}, headers=auth).json()["skipped_secret_keys"] == ["network.proxy_password"]
    # rolling back v2 would turn TLS verification off again → confirmation required
    r = client.post(f"{S}/rollback", json={"version": v1 + 1}, headers=auth)
    assert r.status_code == 409


def test_member_cannot_rollback_system(client, auth, member_auth):
    v = client.patch(S, json={"scope": "system", "set": {"appearance.theme": "dark"}}, headers=auth).json()["version"]
    assert client.post(f"{S}/rollback", json={"version": v}, headers=member_auth).status_code == 403


# ---------- backup & restore ----------

def _note(client, auth, title):
    return client.post("/api/v1/notes", json={"title": title, "body": "本文 " + title}, headers=auth).json()


def test_backup_restore_roundtrip(app, client, auth):
    _note(client, auth, "バックアップ前のメモ")
    client.post("/api/v1/documents/import", files={"file": ("a.md", "# 添付\n\nfile body".encode(), "text/markdown")}, headers=auth)
    b = client.post("/api/v1/backups", json={}, headers=auth)
    assert b.status_code == 201, b.text
    b = b.json()
    assert b["counts"]["notes"] == 2 and b["counts"]["files"] == 1 and b["includes_secrets"]
    path = app.state.config.data_dir / "backups" / b["id"]
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    # change data after backup
    _note(client, auth, "あとから追加したメモ")
    assert client.post(f"/api/v1/backups/{b['id']}/restore", json={}, headers=auth).status_code == 409
    r = client.post(f"/api/v1/backups/{b['id']}/restore", json={"confirm": True}, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["relogin_required"] and r.json()["safety_backup"].endswith("pre-restore.zip")
    titles = [n["title"] for n in client.get("/api/v1/notes", headers=auth).json()["items"]]
    assert titles == ["添付", "バックアップ前のメモ"] or set(titles) == {"添付", "バックアップ前のメモ"}
    assert client.get("/api/v1/search", params={"q": "あとから"}, headers=auth).json()["total"] == 0
    assert client.get("/api/v1/search", params={"q": "file body"}, headers=auth).json()["total"] == 1
    kinds = {x["kind"] for x in client.get("/api/v1/backups", headers=auth).json()["items"]}
    assert kinds == {"manual", "pre-restore"}


def test_backup_without_secrets(client, auth):
    b = client.post("/api/v1/backups", json={"include_secrets": False}, headers=auth).json()
    assert b["includes_secrets"] is False


def test_download_upload_and_corruption(app, client, auth):
    b = client.post("/api/v1/backups", json={}, headers=auth).json()
    data = client.get(f"/api/v1/backups/{b['id']}/download", headers=auth).content
    up = client.post("/api/v1/backups/upload", files={"file": ("x.zip", data, "application/zip")}, headers=auth)
    assert up.status_code == 201 and up.json()["kind"] == "manual" and up.json()["id"].endswith("uploaded.zip")
    # tampered archive
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(buf, "w") as dst:
        for n in src.namelist():
            body = src.read(n)
            dst.writestr(n, body + b"x" if n == "flagship.db" else body)
    r = client.post("/api/v1/backups/upload", files={"file": ("bad.zip", buf.getvalue(), "application/zip")}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "backup.corrupted"
    # zip-slip member
    buf2 = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(buf2, "w") as dst:
        m = json.loads(src.read("manifest.json"))
        m["sha256"]["../evil"] = "0" * 64
        dst.writestr("manifest.json", json.dumps(m))
        for n in src.namelist():
            if n != "manifest.json":
                dst.writestr(n, src.read(n))
        dst.writestr("../evil", b"x")
    r = client.post("/api/v1/backups/upload", files={"file": ("evil.zip", buf2.getvalue(), "application/zip")}, headers=auth)
    assert r.status_code == 422
    r = client.post("/api/v1/backups/upload", files={"file": ("n.zip", b"not a zip", "application/zip")}, headers=auth)
    assert r.json()["error"]["code"] == "backup.invalid"
    assert client.delete(f"/api/v1/backups/{b['id']}", headers=auth).status_code == 409
    assert client.delete(f"/api/v1/backups/{b['id']}", params={"confirm": True}, headers=auth).status_code == 200
    assert client.get("/api/v1/backups/..%2Fflagship.db/download", headers=auth).status_code == 404


def test_members_cannot_backup(client, auth, member_auth):
    assert client.get("/api/v1/backups", headers=member_auth).status_code == 403
    assert client.post("/api/v1/backups", json={}, headers=member_auth).status_code == 403


def test_scheduler_creates_and_prunes(app, client, auth):
    from app.api.backups import run_scheduled
    from app.core import backup as bk
    assert run_scheduled(app) is None  # disabled by default
    client.patch(S, json={"scope": "system", "set": {"backup.enabled": True, "backup.retention_days": 1}}, headers=auth)
    first = run_scheduled(app)
    assert first and first["kind"] == "auto"
    assert run_scheduled(app) is None  # not due yet
    # make the existing auto backup look old → next run creates a new one and prunes the old
    p = bk.Paths(app.state.config.data_dir)
    old = p.backups / first["id"]
    with zipfile.ZipFile(old) as z:
        m = json.loads(z.read("manifest.json")); members = {n: z.read(n) for n in z.namelist() if n != "manifest.json"}
    m["created_at"] = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    renamed = p.backups / "flagship-20200101-000000-auto.zip"
    with zipfile.ZipFile(renamed, "w") as z:
        z.writestr("manifest.json", json.dumps(m))
        for n, b in members.items():
            z.writestr(n, b)
    old.unlink()
    second = run_scheduled(app)
    assert second and second["kind"] == "auto"
    ids = [b["id"] for b in bk.list_backups(p)]
    assert renamed.name not in ids and second["id"] in ids
    checks = {c["id"]: c for c in client.post("/api/v1/system/diagnostics", headers=auth).json()["checks"]}
    assert checks["backup_status"]["status"] == "ok"


def test_export_knowledge_markdown(client, auth):
    client.post("/api/v1/notes", json={"title": "AWS/IAM: 手順?", "body": "# 見出し\n本文", "category": "インフラ", "tags": ["aws"]}, headers=auth)
    client.post("/api/v1/documents/import", files={"file": ("r.txt", "text body".encode(), "text/plain")}, headers=auth)
    r = client.get("/api/v1/export/knowledge", headers=auth)
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    md = [n for n in names if n.startswith("インフラ/") and n.endswith(".md")][0]
    assert "/" not in md.split("/", 1)[1] and ":" not in md and "?" not in md
    text = z.read(md).decode()
    assert text.startswith("---\n") and '"aws"' in text and "本文" in text
    assert any(n.startswith("受信箱/_files/") for n in names) and "index.json" in names
