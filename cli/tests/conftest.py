"""CLI tests run against a real FLAGSHIP Core app in-process (GUI/CLI integration without a network)."""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "cli"))

from app.core.config import CoreConfig  # noqa: E402
from app.main import create_app  # noqa: E402
from flagship.main import app as cli_app  # noqa: E402

PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("FLAGSHIP_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.fail.Keyring")
    monkeypatch.setenv("FLAGSHIP_LANG", "ja")
    monkeypatch.delenv("FLAGSHIP_TOKEN", raising=False)
    monkeypatch.delenv("NO_COLOR", raising=False)


@pytest.fixture
def core(tmp_path):
    return create_app(CoreConfig(data_dir=tmp_path / "data", shared_dir=ROOT / "shared"))


@pytest.fixture
def run(core):
    tc = TestClient(core)

    def _run(*args, input=None, env=None):
        r = CliRunner().invoke(cli_app, list(args), obj={"transport_client": tc}, input=input, env=env)
        return r
    _run.core = core
    return _run


@pytest.fixture
def ready(run, monkeypatch):
    monkeypatch.setenv("FLAGSHIP_SETUP_CODE", run.core.state.setup_token)
    r = run("--json", "setup", "--admin-username", "admin", "--password-stdin", "--yes", input=PASSWORD + "\n")
    assert r.exit_code == 0, r.output
    monkeypatch.delenv("FLAGSHIP_SETUP_CODE")
    return run


def js(r):
    return json.loads(r.stdout)
