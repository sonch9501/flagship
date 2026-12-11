import json

from flagship import exit_codes as ec

from .conftest import PASSWORD, js


def test_version_flag(run):
    r = run("--version")
    assert r.exit_code == 0 and r.stdout.startswith("flagship-cli ")


def test_no_args_non_tty_prints_help(run):
    r = run()
    assert r.exit_code == ec.USAGE and "Usage" in r.stdout


def test_status_before_setup(run):
    r = run("--json", "status")
    assert r.exit_code == 0
    assert js(r)["initialized"] is False


def test_unauthenticated_command(run):
    r = run("--json", "config", "list")
    assert r.exit_code == ec.AUTH
    assert r.stdout == ""
    assert json.loads(r.stderr)["error"]["code"] == "auth.required"


def test_setup_noninteractive_requires_yes(run, monkeypatch):
    monkeypatch.setenv("FLAGSHIP_SETUP_CODE", run.core.state.setup_token)
    r = run("--json", "setup", "--admin-username", "admin", "--password-stdin", input=PASSWORD + "\n")
    assert r.exit_code == ec.VALIDATION  # never approve implicitly


def test_setup_wrong_code(run, monkeypatch):
    monkeypatch.setenv("FLAGSHIP_SETUP_CODE", "WRONG000")
    r = run("--json", "setup", "--admin-username", "admin", "--password-stdin", "--yes", input=PASSWORD + "\n")
    assert r.exit_code == ec.AUTH
    assert json.loads(r.stderr)["error"]["code"] == "setup.invalid_token"


def test_setup_stores_token_securely(ready, tmp_path):
    cred = tmp_path / "cfg" / "credentials.json"
    assert cred.exists() and oct(cred.stat().st_mode & 0o777) == "0o600"
    r = ready("--json", "status")
    assert js(r)["user"]["username"] == "admin"


def test_json_mode_is_pure(ready):
    r = ready("--json", "config", "list", "--mode", "expert")
    data = js(r)  # stdout must parse as a single JSON document
    assert data["mode"] == "expert" and len(data["items"]) > 40
    assert r.stderr == ""


def test_config_set_get(ready):
    r = ready("--json", "config", "set", "appearance.theme", "dark")
    assert r.exit_code == 0, r.stderr
    assert js(r)["changed"] is True
    r = ready("--json", "config", "get", "appearance.theme")
    assert js(r)["value"] == "dark" and js(r)["source"] == "user"


def test_gui_change_visible_in_cli(ready):
    """Acceptance: a shared setting changed from the GUI is reflected in the CLI."""
    from fastapi.testclient import TestClient
    gui = TestClient(ready.core, headers={"X-Flagship-Client": "gui"})
    tok = gui.post("/api/v1/auth/login", json={"username": "admin", "password": PASSWORD}).json()["token"]
    r = gui.patch("/api/v1/settings", json={"scope": "system", "set": {"search.max_results": 50}},
                  headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    got = js(ready("--json", "config", "get", "search.max_results"))
    assert got["value"] == 50 and got["source"] == "system"
    hist = js(ready("--json", "config", "history"))["items"]
    assert hist[0]["client"] == "gui"


def test_config_coerces_by_schema(ready):
    assert ready("--json", "config", "set", "accessibility.text_scale", "1.5").exit_code == 0
    assert ready("--json", "config", "set", "editor.autosave", "off").exit_code == 0
    r = ready("--json", "config", "get", "editor.autosave")
    assert js(r)["value"] is False


def test_config_invalid_value(ready):
    r = ready("--json", "config", "set", "appearance.glass_opacity", "999")
    assert r.exit_code == ec.VALIDATION
    assert json.loads(r.stderr)["error"]["code"] == "settings.invalid_value"


def test_config_unknown_key(ready):
    r = ready("--json", "config", "set", "no.such.key", "1")
    assert r.exit_code == ec.NOT_FOUND


def test_dangerous_change_needs_yes(ready):
    r = ready("--json", "config", "set", "network.tls_verify", "false", "--scope", "system")
    assert r.exit_code == ec.VALIDATION
    r = ready("--json", "config", "get", "network.tls_verify")
    assert js(r)["value"] is True
    r = ready("--json", "config", "set", "network.tls_verify", "false", "--scope", "system", "--yes")
    assert r.exit_code == 0


def test_secret_not_accepted_as_argument(ready):
    r = ready("config", "set", "network.proxy_password", "hunter2", "--scope", "system")
    assert r.exit_code == ec.USAGE


def test_secret_via_stdin_masked(ready):
    r = ready("--json", "config", "set-secret", "network.proxy_password", "--scope", "system", "--stdin",
              input="hunter2-secret\n")
    assert r.exit_code == 0 and "hunter2" not in r.stdout
    r = ready("--json", "config", "get", "network.proxy_password")
    assert js(r)["value"] == "********"


def test_dry_run_does_not_apply(ready):
    r = ready("--json", "config", "set", "rag.chunk_size", "1200", "--scope", "system", "--dry-run")
    assert js(r)["dry_run"] is True and js(r)["impacts"] == ["reindex"]
    assert js(ready("--json", "config", "get", "rag.chunk_size"))["value"] == 800


def test_export_import(ready, tmp_path):
    ready("--json", "config", "set", "appearance.theme", "light")
    f = tmp_path / "s.json"
    assert ready("--json", "config", "export", str(f)).exit_code == 0
    assert "light" in f.read_text()
    assert ready("--json", "config", "reset", "--yes").exit_code == 0
    r = ready("--json", "config", "import", str(f))
    assert r.exit_code == ec.VALIDATION  # import needs explicit approval in automation
    r = ready("--json", "config", "import", str(f), "--yes")
    assert r.exit_code == 0
    assert js(ready("--json", "config", "get", "appearance.theme"))["value"] == "light"


def test_history_records_cli_client(ready):
    ready("--json", "config", "set", "appearance.theme", "dark")
    items = js(ready("--json", "config", "history"))["items"]
    assert items[0]["client"] == "cli" and items[0]["changes"][0]["key"] == "appearance.theme"


def test_doctor(ready):
    r = ready("--json", "doctor")
    assert r.exit_code == 0
    assert {c["id"] for c in js(r)["checks"]} >= {"core", "database", "storage"}
    r = ready("--plain", "doctor")
    assert "FLAGSHIP Diagnostics" in r.stdout and "\x1b[" not in r.stdout


def test_doctor_report_file(ready, tmp_path):
    f = tmp_path / "diag.txt"
    assert ready("doctor", "--report", str(f)).exit_code == 0
    assert "FLAGSHIP Diagnostics" in f.read_text()


def test_planned_command_exit_code(ready):
    r = ready("--json", "agent", "run")
    assert r.exit_code == ec.NOT_IMPLEMENTED
    assert json.loads(r.stderr)["error"]["code"] == "feature.not_implemented"


def test_login_logout(ready):
    assert ready("--json", "logout").exit_code == 0
    assert ready("--json", "config", "list").exit_code == ec.AUTH
    r = ready("--json", "login", "-u", "admin", "--password-stdin", input="wrong-password!!\n")
    assert r.exit_code == ec.AUTH
    r = ready("--json", "login", "-u", "admin", "--password-stdin", input=PASSWORD + "\n")
    assert r.exit_code == 0 and js(r)["user"]["role"] == "admin"


def test_login_requires_stdin_when_noninteractive(ready):
    r = ready("login", "-u", "admin")
    assert r.exit_code == ec.USAGE


def test_connection_error(tmp_path):
    from typer.testing import CliRunner
    from flagship.main import app
    r = CliRunner().invoke(app, ["--json", "--server", "http://127.0.0.1:1", "--timeout", "2", "status"])
    assert r.exit_code == ec.CONNECTION
    assert json.loads(r.stderr)["error"]["code"] == "connection.failed"
