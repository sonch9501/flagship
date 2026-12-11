import zipfile

from flagship import exit_codes as ec

from .conftest import js


def test_backup_restore_export_cli(ready, tmp_path):
    ready("--json", "note", "add", "復元テスト", input="before\n")
    r = ready("--json", "backup", "create")
    assert r.exit_code == 0, r.stderr
    bid = js(r)["id"]
    assert js(ready("--json", "backup", "list"))["items"][0]["id"] == bid
    out = tmp_path / "b.zip"
    assert ready("--json", "backup", "download", bid, "-o", str(out)).exit_code == 0 and zipfile.is_zipfile(out)
    ready("--json", "note", "add", "あとで追加", input="after\n")
    assert ready("--json", "restore", bid).exit_code == ec.VALIDATION  # needs --yes non-interactively
    r = ready("--json", "restore", str(out), "--yes")  # upload a local file and restore it
    assert r.exit_code == 0, r.stderr
    assert js(r)["relogin_required"] is True
    exp = tmp_path / "k.zip"
    assert ready("--json", "export", "-o", str(exp)).exit_code == 0
    names = zipfile.ZipFile(exp).namelist()
    assert any("復元テスト" in n for n in names) and not any("あとで追加" in n for n in names)


def test_config_rollback_cli(ready):
    ready("--json", "config", "set", "appearance.theme", "light")
    v = js(ready("--json", "config", "set", "appearance.theme", "dark"))["version"]
    r = ready("--json", "config", "rollback", str(v), "--yes")
    assert r.exit_code == 0, r.stderr
    assert js(ready("--json", "config", "get", "appearance.theme"))["value"] == "light"
