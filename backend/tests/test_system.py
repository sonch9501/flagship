def test_health_unauthenticated(client):
    r = client.get("/api/v1/system/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_info_requires_auth(client, auth):
    assert client.get("/api/v1/system/info").status_code == 401
    assert client.get("/api/v1/system/info", headers=auth).json()["initialized"] is True


def test_diagnostics(client, auth):
    r = client.post("/api/v1/system/diagnostics", headers=auth).json()
    ids = {c["id"] for c in r["checks"]}
    assert {"core", "database", "storage", "search_engine", "rag_index", "llm_gateway", "external_ai_providers",
            "opencode_server", "mcp_connections", "backup_status", "disk_usage", "network",
            "application_version"} <= ids
    assert all(c["status"] in {"ok", "warning", "error", "unconfigured"} for c in r["checks"])
    assert r["host"] is None  # detail only on request
    text = client.post("/api/v1/system/diagnostics?format=text", headers=auth).text
    assert "FLAGSHIP Diagnostics" in text and "未設定" in text


def test_diagnostics_no_secrets(client, auth):
    client.patch("/api/v1/settings", json={"scope": "system", "set": {"network.proxy_password": "s3cr3t-value"}},
                 headers=auth)
    r = client.post("/api/v1/system/diagnostics", headers={**auth, "X-Flagship-Detail": "1"})
    assert "s3cr3t" not in r.text


def test_unhandled_errors_hide_internals(app, client):
    def boom():
        raise RuntimeError("db password=topsecret")
    app.add_api_route("/api/v1/_boom", boom)
    app.router.routes.insert(0, app.router.routes.pop())  # ahead of the SPA catch-all

    from fastapi.testclient import TestClient
    c = TestClient(app, raise_server_exceptions=False)
    r = c.get("/api/v1/_boom")
    assert r.status_code == 500 and "topsecret" not in r.text and r.json()["error"]["code"] == "internal"


def test_spa_served_with_security_headers(app, client):
    from app.core.config import REPO_ROOT
    if not (REPO_ROOT / "frontend/dist/index.html").exists():
        return
    r = client.get("/settings/appearance")
    assert r.status_code == 200 and "<div id=\"root\">" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"
    assert client.get("/api/v1/nope").json()["error"]["code"] == "not_found"
