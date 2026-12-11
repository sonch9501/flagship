import json

import httpx

from flagship import exit_codes as ec

from .conftest import js

KEY = "sk-or-v1-0123456789abcdef0123456789abcdef"


def test_note_lifecycle(ready):
    r = ready("--json", "note", "add", "AWS IAM エラー対応", "-c", "インフラ", "-t", "aws", input="AccessDenied はポリシーを確認\n")
    assert r.exit_code == 0, r.stderr
    nid = js(r)["id"]
    assert js(r)["body"].startswith("AccessDenied")
    r = ready("--json", "note", "list", "-c", "インフラ")
    assert js(r)["total"] == 1
    r = ready("--json", "note", "edit", str(nid), "--stdin", input="AccessDenied は IAM ポリシーと SCP を確認\n")
    assert r.exit_code == 0
    r = ready("--json", "search", "SCP")
    assert js(r)["total"] == 1 and "\x02" not in r.stdout  # markers stripped in JSON
    r = ready("--plain", "search", "SCP")
    assert "[SCP]" in r.stdout
    assert ready("--json", "note", "delete", str(nid)).exit_code == 0
    assert js(ready("--json", "search", "SCP"))["total"] == 0
    assert ready("--json", "note", "delete", str(nid), "--permanent").exit_code == ec.VALIDATION  # needs --yes
    assert ready("--json", "note", "restore", str(nid)).exit_code == 0
    r = ready("--plain", "note", "show", str(nid))
    assert "IAM ポリシー" in r.stdout


def test_import(ready, tmp_path):
    a = tmp_path / "手順.md"
    a.write_text("# DNS 障害\n\nnamed を再起動する", encoding="utf-8")
    b = tmp_path / "bin.exe"
    b.write_bytes(b"MZ")
    r = ready("--json", "import", str(a), str(b), "-c", "手順書")
    assert r.exit_code == ec.VALIDATION
    out = js(r)
    assert out["imported"][0]["title"] == "DNS 障害" and out["failed"][0]["error"]["code"] == "import.unsupported"
    assert js(ready("--json", "search", "named"))["total"] == 1


def _mock(core):
    def handler(req):
        if req.headers.get("authorization") != f"Bearer {KEY}":
            return httpx.Response(401, json={})
        if req.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {"limit": None, "limit_remaining": None, "usage": 1.25, "is_free_tier": False}})
        return httpx.Response(200, json={"data": [{"id": "anthropic/claude-sonnet-4.5", "name": "Claude Sonnet 4.5",
                                                   "context_length": 200000, "created": 2,
                                                   "pricing": {"prompt": "0.000003", "completion": "0.000015"}}]})
    core.state.http_transport = httpx.MockTransport(handler)


def test_provider_openrouter(ready):
    _mock(ready.core)
    r = ready("provider", "add", "openrouter", "sk-or-v1-in-argv")  # key as an argument is refused (extra arg)
    assert r.exit_code != 0
    r = ready("--json", "provider", "add", "openrouter")  # non-interactive without --stdin
    assert r.exit_code == ec.USAGE
    r = ready("--json", "provider", "add", "openrouter", "--stdin", "-m", "anthropic/claude-sonnet-4.5", input=KEY + "\n")
    assert r.exit_code == 0, r.stderr
    assert KEY not in r.stdout and js(r)["api_key_hint"].endswith("cdef")
    pid = str(js(r)["id"])
    assert js(ready("--json", "provider", "test", pid))["ok"] is True
    r = ready("--plain", "model", "list")
    assert "anthropic/claude-sonnet-4.5" in r.stdout and "3.00" in r.stdout
    r = ready("--json", "provider", "add", "openrouter", "--stdin", input="sk-or-v1-badbadbadbadbad\n")
    assert r.exit_code == ec.VALIDATION and json.loads(r.stderr)["error"]["code"] == "provider.auth_failed"
    assert ready("--json", "provider", "remove", pid).exit_code == ec.VALIDATION
    assert ready("--json", "provider", "remove", pid, "--yes").exit_code == 0


def test_index_status_and_search_mode(ready, monkeypatch):
    import math
    from app.knowledge import search as _s
    monkeypatch.setattr(_s, "MIN_SIMILARITY", 0.2)
    from app.intelligence.embeddings import Embedder

    class Fake(Embedder):
        def __init__(self):
            super().__init__("local", "fake", 300, "fake:1")

        def embed(self, texts, *, query=False):
            out = []
            for t in texts:
                v = [0.0] * 32
                for i in range(len(t) - 1):
                    v[hash(t[i:i + 2]) % 32] += 1
                n = math.sqrt(sum(x * x for x in v)) or 1
                out.append([x / n for x in v])
            return out
    ready.core.state.embedder_override = Fake()
    assert ready("--json", "config", "set", "search.semantic", "true", "--scope", "system").exit_code == 0
    ready("--json", "note", "add", "ログインできない時の対処", input="パスワード再設定\n")
    ready.core.state.indexer.run_once()
    s = js(ready("--json", "index", "status"))
    assert s["indexed"] == 1 and s["enabled"]
    r = js(ready("--json", "search", "ログイン失敗"))
    assert r["mode"] == "hybrid" and r["items"][0]["match"] == "semantic"
    assert js(ready("--json", "search", "ログイン失敗", "-m", "keyword"))["total"] == 0
    assert ready("--json", "index", "rebuild").exit_code == ec.VALIDATION
    assert ready("--json", "index", "rebuild", "--yes").exit_code == 0
