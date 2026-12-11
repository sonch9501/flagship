import json

import httpx
import pytest

KEY = "sk-or-v1-0123456789abcdef0123456789abcdef"
MODELS = {"data": [
    {"id": "anthropic/claude-sonnet-4.5", "name": "Anthropic: Claude Sonnet 4.5", "context_length": 200000,
     "pricing": {"prompt": "0.000003", "completion": "0.000015"}, "created": 1760000000},
    {"id": "anthropic/claude-3-haiku", "name": "Anthropic: Claude 3 Haiku", "context_length": 200000,
     "pricing": {"prompt": "0.00000025", "completion": "0.00000125"}, "created": 1700000000},
    {"id": "meta-llama/llama-3.3-70b-instruct:free", "name": "Llama 3.3 70B (free)", "context_length": 131072,
     "pricing": {"prompt": "0", "completion": "0"}, "created": 1730000000},
]}


@pytest.fixture
def upstream(app):
    calls = []

    def handler(req: httpx.Request):
        calls.append(req)
        if req.headers.get("authorization") != f"Bearer {KEY}":
            return httpx.Response(401, json={"error": {"message": "No auth credentials found"}})
        if req.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {"label": "sk-or-v1-012...cdef", "limit": 20, "limit_remaining": 17.5,
                                                     "usage": 2.5, "is_free_tier": False, "limit_reset": "monthly"}})
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json=MODELS)
        return httpx.Response(404)
    app.state.http_transport = httpx.MockTransport(handler)
    return calls


def test_catalog(client, auth):
    kinds = {c["kind"] for c in client.get("/api/v1/providers/catalog", headers=auth).json()["items"]}
    assert "openrouter" in kinds


def test_add_openrouter_tests_key_and_encrypts(app, client, auth, upstream):
    r = client.post("/api/v1/providers/test-key", json={"api_key": KEY}, headers=auth)
    assert r.status_code == 200 and r.json()["key"]["limit_remaining"] == 17.5 and r.json()["models_count"] == 3
    r = client.post("/api/v1/providers", json={"kind": "openrouter", "api_key": KEY, "default_model": "anthropic/claude-sonnet-4.5"},
                    headers=auth)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["api_key_hint"] == "sk-or-v1-…cdef" and KEY not in r.text and body["last_test_ok"] is True
    assert upstream[0].headers["x-title"] == "FLAGSHIP"
    from app.core.db import AuditLog, Provider
    with app.state.sessionmaker() as db:
        row = db.query(Provider).one()
        assert KEY not in row.api_key_enc and app.state.vault.decrypt(row.api_key_enc) == KEY
        assert all(KEY not in json.dumps(a.detail) for a in db.query(AuditLog))
    vault = app.state.config.data_dir / "vault.key"
    assert oct(vault.stat().st_mode & 0o777) == "0o600"
    assert KEY not in client.get("/api/v1/providers", headers=auth).text
    exp = client.post("/api/v1/settings/export", json={"scope": "system"}, headers=auth).text
    assert KEY not in exp


def test_bad_key_is_not_saved(client, auth, upstream):
    r = client.post("/api/v1/providers", json={"api_key": "sk-or-v1-wrongwrongwrong"}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "provider.auth_failed"
    assert r.json()["error"]["title"] == "APIキーが正しくありません"
    assert client.get("/api/v1/providers", headers=auth).json()["items"] == []


def test_models_sorted_recommended_and_filter(client, auth, upstream):
    pid = client.post("/api/v1/providers", json={"api_key": KEY}, headers=auth).json()["id"]
    r = client.get(f"/api/v1/providers/{pid}/models", headers=auth).json()
    assert r["items"][0]["id"] == "anthropic/claude-sonnet-4.5" and r["items"][0]["recommended"]
    assert r["items"][0]["prompt_per_mtok"] == 3.0 and r["items"][0]["completion_per_mtok"] == 15.0
    free = client.get(f"/api/v1/providers/{pid}/models", params={"free_only": True}, headers=auth).json()
    assert [m["id"] for m in free["items"]] == ["meta-llama/llama-3.3-70b-instruct:free"]
    q = client.get(f"/api/v1/providers/{pid}/models", params={"q": "haiku"}, headers=auth).json()
    assert q["total"] == 1


def test_test_and_update_and_delete(client, auth, upstream):
    pid = client.post("/api/v1/providers", json={"api_key": KEY}, headers=auth).json()["id"]
    assert client.post(f"/api/v1/providers/{pid}/test", headers=auth).json()["ok"] is True
    r = client.patch(f"/api/v1/providers/{pid}", json={"default_model": "anthropic/claude-3-haiku"}, headers=auth)
    assert r.json()["default_model"] == "anthropic/claude-3-haiku"
    r = client.patch(f"/api/v1/providers/{pid}", json={"api_key": "sk-or-v1-badbadbadbad"}, headers=auth)
    assert r.status_code == 422
    assert client.delete(f"/api/v1/providers/{pid}", headers=auth).status_code == 409
    assert client.delete(f"/api/v1/providers/{pid}", params={"confirm": True}, headers=auth).status_code == 200


def test_members_cannot_manage(client, auth, member_auth, upstream):
    assert client.post("/api/v1/providers", json={"api_key": KEY}, headers=member_auth).status_code == 403
    assert client.post("/api/v1/providers/test-key", json={"api_key": KEY}, headers=member_auth).status_code == 403
    assert client.get("/api/v1/providers", headers=member_auth).status_code == 200


def test_unreachable(app, client, auth):
    def boom(req):
        raise httpx.ConnectError("dns")
    app.state.http_transport = httpx.MockTransport(boom)
    r = client.post("/api/v1/providers/test-key", json={"api_key": KEY}, headers=auth)
    assert r.status_code == 502 and r.json()["error"]["code"] == "provider.unreachable"


def test_diagnostics_reflect_provider(client, auth, upstream):
    client.post("/api/v1/providers", json={"api_key": KEY}, headers=auth)
    checks = {c["id"]: c for c in client.post("/api/v1/system/diagnostics", headers=auth).json()["checks"]}
    assert checks["external_ai_providers"]["status"] == "ok"
    assert checks["search_engine"]["status"] == "ok"
