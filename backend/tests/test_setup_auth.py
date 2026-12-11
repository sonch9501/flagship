from .conftest import ADMIN


def test_setup_status_before_init(client):
    r = client.get("/api/v1/setup/status")
    assert r.json()["initialized"] is False


def test_setup_requires_token(client):
    r = client.post("/api/v1/setup/initialize", json=ADMIN, headers={"X-Setup-Token": "WRONG"})
    assert r.status_code == 403
    err = r.json()["error"]
    assert err["code"] == "setup.invalid_token"
    assert err["title"] and err["cause"] and err["resolution"]


def test_setup_token_file_permissions(app):
    path = app.state.config.data_dir / "setup-token"
    assert path.exists()
    assert oct(path.stat().st_mode & 0o777) == "0o600"


def test_setup_disabled_after_init(app, client, admin_token):
    assert not (app.state.config.data_dir / "setup-token").exists()
    r = client.post("/api/v1/setup/initialize", json=ADMIN, headers={"X-Setup-Token": app.state.setup_token})
    assert r.status_code == 409
    assert client.get("/api/v1/setup/status").json()["initialized"] is True


def test_weak_password_rejected(app, client):
    r = client.post("/api/v1/setup/initialize", json={**ADMIN, "admin_password": "short"},
                    headers={"X-Setup-Token": app.state.setup_token})
    assert r.status_code == 422


def test_login_logout(client, admin_token):
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "nope"})
    assert r.status_code == 401
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": ADMIN["admin_password"]})
    tok = r.json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/v1/auth/me", headers=h).json()["role"] == "admin"
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 200
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_error_language(client):
    r = client.get("/api/v1/auth/me", headers={"Accept-Language": "en-US"})
    assert r.json()["error"]["title"] == "Sign-in required"
    r = client.get("/api/v1/auth/me")
    assert r.json()["error"]["title"] == "ログインが必要です"


def test_failed_login_is_audited(app, client, admin_token):
    client.post("/api/v1/auth/login", json={"username": "admin", "password": "bad"})
    from app.core.db import AuditLog
    with app.state.sessionmaker() as db:
        assert db.query(AuditLog).filter_by(action="auth.login", outcome="denied").count() == 1


def test_gui_cookie_session_and_csrf_guard(app, admin_token):
    from fastapi.testclient import TestClient
    gui = TestClient(app)
    r = gui.post("/api/v1/auth/login", json={"username": "admin", "password": ADMIN["admin_password"],
                                             "session_cookie": True}, headers={"X-Flagship-Client": "gui"})
    assert r.status_code == 200 and r.json()["token"] is None
    assert "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
    assert gui.get("/api/v1/auth/me").status_code == 200
    # state-changing request with cookie but without the custom header is rejected (CSRF)
    assert gui.patch("/api/v1/settings", json={"set": {"appearance.theme": "dark"}}).status_code == 403
    assert gui.patch("/api/v1/settings", json={"set": {"appearance.theme": "dark"}},
                     headers={"X-Flagship-Client": "gui"}).status_code == 200
    gui.post("/api/v1/auth/logout", headers={"X-Flagship-Client": "gui"})
    assert gui.get("/api/v1/auth/me").status_code == 401
