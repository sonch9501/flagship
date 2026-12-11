import pytest
from fastapi.testclient import TestClient

from app.core.config import REPO_ROOT, CoreConfig
from app.main import create_app

ADMIN = {"admin_username": "admin", "admin_password": "correct-horse-battery"}


@pytest.fixture
def app(tmp_path):
    cfg = CoreConfig(data_dir=tmp_path / "data", shared_dir=REPO_ROOT / "shared", database_url=None)
    return create_app(cfg)


@pytest.fixture
def client(app):
    return TestClient(app, headers={"X-Flagship-Client": "cli"})


@pytest.fixture
def admin_token(app, client):
    r = client.post("/api/v1/setup/initialize", json=ADMIN, headers={"X-Setup-Token": app.state.setup_token})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture
def auth(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def member_auth(app, client, auth):
    from app.core.db import User
    from app.security.passwords import hash_password
    with app.state.sessionmaker() as db:
        db.add(User(username="member", password_hash=hash_password("member-password-1"), role="member"))
        db.commit()
    r = client.post("/api/v1/auth/login", json={"username": "member", "password": "member-password-1"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}
