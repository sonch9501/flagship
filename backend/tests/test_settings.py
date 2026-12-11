import json

from app.core.db import AuditLog

S = "/api/v1/settings"


def test_schema_localized(client, auth):
    r = client.get(f"{S}/schema", headers=auth)
    body = r.json()
    keys = {s["key"] for s in body["settings"]}
    assert "appearance.theme" in keys
    theme = next(s for s in body["settings"] if s["key"] == "appearance.theme")
    assert theme["label"] == "テーマ"
    assert len(body["categories"]) == 25


def test_essential_hides_expert(client, auth):
    ess = {i["key"] for i in client.get(S, headers=auth).json()["items"]}
    exp = {i["key"] for i in client.get(S, params={"mode": "expert"}, headers=auth).json()["items"]}
    assert "rag.top_k" not in ess and "rag.top_k" in exp
    assert ess < exp


def test_search(client, auth):
    items = client.get(S, params={"q": "透明", "mode": "expert"}, headers=auth).json()["items"]
    assert {"appearance.glass_opacity"} <= {i["key"] for i in items}


def test_setup_values_applied(client, auth):
    items = {i["key"]: i for i in client.get(S, headers=auth).json()["items"]}
    assert items["general.ui_mode"]["value"] == "essential"
    assert items["general.ui_mode"]["source"] == "system"


def test_patch_validate_and_precedence(client, auth):
    r = client.patch(S, json={"scope": "user", "set": {"appearance.glass_opacity": 150}}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "settings.invalid_value"
    r = client.patch(S, json={"scope": "system", "set": {"appearance.theme": "dark"}}, headers=auth)
    assert r.status_code == 200
    r = client.patch(S, json={"scope": "device", "set": {"appearance.theme": "oled_black"}},
                     headers={**auth, "X-Flagship-Device": "mbp"})
    assert r.status_code == 200
    eff = {i["key"]: i for i in client.get(S, headers={**auth, "X-Flagship-Device": "mbp"}).json()["items"]}
    assert eff["appearance.theme"]["value"] == "oled_black" and eff["appearance.theme"]["source"] == "device"
    other = {i["key"]: i for i in client.get(S, headers={**auth, "X-Flagship-Device": "ipad"}).json()["items"]}
    assert other["appearance.theme"]["value"] == "dark"


def test_scope_not_allowed(client, auth):
    r = client.patch(S, json={"scope": "user", "set": {"network.tls_verify": False}, "confirm": True}, headers=auth)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "settings.scope_not_allowed"


def test_dangerous_change_requires_confirmation(client, auth):
    body = {"scope": "system", "set": {"network.tls_verify": False}}
    r = client.post(f"{S}/validate", json=body, headers=auth)
    assert r.json()["requires_confirmation"] == ["network.tls_verify"]
    r = client.patch(S, json=body, headers=auth)
    assert r.status_code == 409 and r.json()["error"]["code"] == "settings.confirmation_required"
    r = client.patch(S, json={**body, "confirm": True}, headers=auth)
    assert r.status_code == 200


def test_member_cannot_write_system_or_override_lock(client, auth, member_auth):
    r = client.patch(S, json={"scope": "system", "set": {"appearance.theme": "dark"}}, headers=member_auth)
    assert r.status_code == 403
    r = client.patch(S, json={"scope": "system", "set": {"privacy.external_ai_sending": "disabled"},
                              "lock": {"privacy.external_ai_sending": True}}, headers=auth)
    assert r.status_code == 200
    r = client.patch(S, json={"scope": "user", "set": {"privacy.external_ai_sending": "allowed"}, "confirm": True},
                     headers=member_auth)
    assert r.status_code == 403 and r.json()["error"]["code"] == "settings.locked_by_policy"
    items = {i["key"]: i for i in client.get(S, headers=member_auth).json()["items"]}
    assert items["privacy.external_ai_sending"]["locked_by"] == "system"
    assert items["privacy.external_ai_sending"]["editable"] is False


def test_member_cannot_lock(client, member_auth):
    r = client.patch(S, json={"scope": "user", "lock": {"appearance.theme": True}}, headers=member_auth)
    assert r.status_code == 403


def test_secret_masked_everywhere(app, client, auth):
    r = client.patch(S, json={"scope": "system", "set": {"network.proxy_password": "hunter2-secret"}}, headers=auth)
    assert r.status_code == 200
    assert "hunter2" not in r.text
    lst = client.get(S, params={"mode": "expert"}, headers=auth).text
    assert "hunter2" not in lst and "********" in lst
    assert "hunter2" not in client.get(f"{S}/history", headers=auth).text
    exp = client.post(f"{S}/export", json={"scope": "system"}, headers=auth).json()
    assert "network.proxy_password" not in exp["values"]
    with app.state.sessionmaker() as db:
        assert all("hunter2" not in json.dumps(a.detail) for a in db.query(AuditLog))


def test_version_conflict(client, auth):
    v = client.get(S, headers=auth).json()["version"]
    assert client.patch(S, json={"set": {"appearance.theme": "light"}, "base_version": v}, headers=auth).status_code == 200
    r = client.patch(S, json={"set": {"appearance.theme": "dark"}, "base_version": v}, headers=auth)
    assert r.status_code == 409 and r.json()["error"]["code"] == "settings.version_conflict"


def test_impacts_and_history(client, auth):
    r = client.patch(S, json={"scope": "system", "set": {"rag.chunk_size": 1000}}, headers=auth)
    assert r.json()["reindex_required"] is True
    hist = client.get(f"{S}/history", headers=auth).json()["items"]
    assert hist[0]["changes"][0] == {"key": "rag.chunk_size", "old": None, "new": 1000, "unset": False, "was_set": False,
                                    "effective_before": 800}
    assert hist[0]["client"] == "cli"


def test_reset(client, auth):
    client.patch(S, json={"set": {"appearance.theme": "light", "editor.autosave": False}}, headers=auth)
    r = client.post(f"{S}/reset", json={"scope": "user"}, headers=auth)
    assert r.status_code == 409
    r = client.post(f"{S}/reset", json={"scope": "user", "keys": ["appearance.theme"]}, headers=auth)
    assert r.status_code == 200
    items = {i["key"]: i for i in client.get(S, headers=auth).json()["items"]}
    assert items["appearance.theme"]["is_default"] and items["editor.autosave"]["value"] is False


def test_unset_nullable(client, auth):
    client.patch(S, json={"scope": "system", "set": {"opencode.endpoint": "http://localhost:4096"}}, headers=auth)
    r = client.patch(S, json={"scope": "system", "unset": ["opencode.endpoint"]}, headers=auth)
    assert r.status_code == 200 and r.json()["applied"][0]["unset"] is True


def test_export_import_roundtrip(client, auth):
    client.patch(S, json={"set": {"appearance.theme": "light", "accessibility.text_scale": 1.25}}, headers=auth)
    doc = client.post(f"{S}/export", json={"scope": "user"}, headers=auth).json()
    client.post(f"{S}/reset", json={"scope": "user", "confirm": True}, headers=auth)
    dry = client.post(f"{S}/import", json={"scope": "user", "document": doc, "dry_run": True}, headers=auth).json()
    assert dry["valid"] and len(dry["diff"]) == 2
    r = client.post(f"{S}/import", json={"scope": "user", "document": doc}, headers=auth)
    assert r.status_code == 200
    items = {i["key"]: i for i in client.get(S, headers=auth).json()["items"]}
    assert items["accessibility.text_scale"]["value"] == 1.25
    bad = client.post(f"{S}/import", json={"scope": "user", "document": {"format": "x"}}, headers=auth)
    assert bad.json()["error"]["code"] == "settings.import_invalid"
