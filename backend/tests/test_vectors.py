import json
import math
import zlib

import httpx
import pytest

from app.intelligence.embeddings import Embedder
from app.knowledge.vectors import split

S = "/api/v1/settings"


class FakeEmbedder(Embedder):
    """Deterministic character-bigram hashing embedder: texts sharing bigrams are close."""
    def __init__(self, sig="fake:v1", dims=64):
        super().__init__("local", "fake", 300, sig)
        self.dims, self.calls = dims, 0

    def embed(self, texts, *, query=False):
        self.calls += 1
        out = []
        for t in texts:
            v = [0.0] * self.dims
            t = t.lower()
            for i in range(len(t) - 1):
                v[zlib.crc32(t[i:i + 2].encode()) % self.dims] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1
            out.append([x / n for x in v])
        return out


@pytest.fixture(autouse=True)
def _loose_threshold(monkeypatch):
    from app.knowledge import search
    monkeypatch.setattr(search, "MIN_SIMILARITY", 0.2)  # the toy embedder yields lower cosines than real models


@pytest.fixture
def semantic(app, client, auth):
    app.state.embedder_override = FakeEmbedder()
    client.patch(S, json={"scope": "system", "set": {"search.semantic": True}}, headers=auth)
    return app.state.indexer


def _note(client, auth, title, body, **kw):
    return client.post("/api/v1/notes", json={"title": title, "body": body, **kw}, headers=auth).json()


def test_split_respects_size_and_title():
    parts = split("タイトル", "あ" * 700 + "\n\n" + "い" * 50, 300, 60)
    assert all(len(p) <= 300 + len("タイトル\n") for p in parts) and all(p.startswith("タイトル\n") for p in parts)
    assert len(parts) >= 3


def test_index_and_semantic_search(app, client, auth, semantic):
    _note(client, auth, "ログインできない時の対処", "パスワードを再設定し、アカウントロックを解除する。")
    _note(client, auth, "バックアップ手順", "毎晩2時にスナップショットを取得する。")
    _note(client, auth, "議事録", "来週の定例について話した。")
    r = semantic.run_once()
    assert r["indexed"] == 3
    st = client.get("/api/v1/index/status", headers=auth).json()
    assert st["indexed"] == 3 and st["pending"] == 0 and st["dims"] == 64 and st["enabled"]
    # keyword search alone cannot find this phrasing; semantic finds it
    kw = client.get("/api/v1/search", params={"q": "ログイン失敗", "mode": "keyword"}, headers=auth).json()
    assert kw["total"] == 0
    hy = client.get("/api/v1/search", params={"q": "ログイン失敗"}, headers=auth).json()
    assert hy["mode"] == "hybrid" and hy["items"][0]["title"] == "ログインできない時の対処"
    assert hy["items"][0]["match"] == "semantic" and "similarity" in hy["items"][0]
    both = client.get("/api/v1/search", params={"q": "バックアップ"}, headers=auth).json()
    assert both["items"][0]["match"] == "both"


def test_incremental_and_trash(app, client, auth, semantic):
    n = _note(client, auth, "古い", "内容A")
    semantic.run_once()
    calls = semantic.embedder(None).calls if False else app.state.embedder_override.calls
    assert semantic.run_once()["indexed"] == 0  # nothing changed → no embedding calls
    assert app.state.embedder_override.calls == calls
    client.patch(f"/api/v1/notes/{n['id']}", json={"body": "内容B 変更後"}, headers=auth)
    assert semantic.run_once()["indexed"] == 1
    client.delete(f"/api/v1/notes/{n['id']}", headers=auth)
    semantic.run_once()
    st = client.get("/api/v1/index/status", headers=auth).json()
    assert st["indexed"] == 0 and st["chunks"] == 0


def test_model_change_rebuilds(app, client, auth, semantic):
    _note(client, auth, "a", "テキスト")
    semantic.run_once()
    app.state.embedder_override = FakeEmbedder(sig="fake:v2", dims=32)
    assert semantic.run_once()["indexed"] == 1
    assert client.get("/api/v1/index/status", headers=auth).json()["dims"] == 32


def test_rebuild_endpoint(app, client, auth, semantic):
    _note(client, auth, "a", "テキスト")
    semantic.run_once()
    assert client.post("/api/v1/index/rebuild", json={}, headers=auth).status_code == 409
    assert client.post("/api/v1/index/rebuild", json={"confirm": True}, headers=auth).status_code == 200
    assert client.get("/api/v1/index/status", headers=auth).json()["indexed"] == 0
    semantic.run_once()
    assert client.get("/api/v1/index/status", headers=auth).json()["indexed"] == 1


def test_disabled_falls_back_to_keyword(app, client, auth):
    _note(client, auth, "ログインできない", "x")
    r = client.get("/api/v1/search", params={"q": "ログインできない"}, headers=auth).json()
    assert r["mode"] == "keyword" and r["total"] == 1


def test_openrouter_embedding_requires_confirmation_and_privacy(app, client, auth):
    r = client.patch(S, json={"scope": "system", "set": {"search.embedding_provider": "openrouter"}}, headers=auth)
    assert r.status_code == 409  # sending content externally needs explicit confirmation
    client.patch(S, json={"scope": "system", "set": {"privacy.external_ai_sending": "disabled", "search.semantic": True}}, headers=auth)
    client.patch(S, json={"scope": "system", "set": {"search.embedding_provider": "openrouter"}, "confirm": True}, headers=auth)
    _note(client, auth, "a", "b")
    assert app.state.indexer.run_once() == {"error": "index.external_blocked"}
    checks = {c["id"]: c for c in client.post("/api/v1/system/diagnostics", headers=auth).json()["checks"]}
    assert checks["rag_index"]["status"] == "error"


def test_openrouter_embeddings_backend(app, client, auth):
    key = "sk-or-v1-0123456789abcdef0123456789abcdef"
    seen = []

    def handler(req):
        if req.url.path.endswith("/embeddings"):
            body = json.loads(req.content)
            seen.append(body)
            return httpx.Response(200, json={"data": [{"index": i, "embedding": [1.0, float(i), 0.5]} for i in range(len(body["input"]))]})
        if req.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {}})
        return httpx.Response(200, json={"data": []})
    app.state.http_transport = httpx.MockTransport(handler)
    client.post("/api/v1/providers", json={"api_key": key}, headers=auth)
    client.patch(S, json={"scope": "system", "set": {"search.semantic": True, "search.embedding_provider": "openrouter",
                                                     "privacy.external_ai_sending": "allowed"}, "confirm": True}, headers=auth)
    _note(client, auth, "社外秘でないメモ", "内容")
    r = app.state.indexer.run_once()
    assert r["indexed"] == 1 and seen[0]["model"] == "openai/text-embedding-3-small"


def test_ollama_provider_and_embeddings(app, client, auth):
    def handler(req):
        p = req.url.path
        if p == "/api/version":
            return httpx.Response(200, json={"version": "0.40.6"})
        if p == "/api/tags":
            return httpx.Response(200, json={"models": [
                {"name": "gemma4:12b", "size": 7e9, "details": {"family": "gemma4", "parameter_size": "11.9B", "context_length": 262144},
                 "capabilities": ["completion", "vision"]},
                {"name": "bge-m3:latest", "size": 1.2e9, "details": {"family": "bert", "parameter_size": "567M"}, "capabilities": ["embedding"]}]})
        if p == "/api/embed":
            body = json.loads(req.content)
            return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3, 0.4] for _ in body["input"]]})
        return httpx.Response(404)
    app.state.http_transport = httpx.MockTransport(handler)
    r = client.post("/api/v1/providers", json={"kind": "ollama"}, headers=auth)
    assert r.status_code == 201, r.text
    pr = r.json()
    assert pr["local"] and pr["base_url"] == "http://127.0.0.1:11434" and pr["test"]["embedding_models"] == ["bge-m3:latest"]
    models = client.get(f"/api/v1/providers/{pr['id']}/models", headers=auth).json()["items"]
    assert {m["id"] for m in models} == {"gemma4:12b", "bge-m3:latest"} and all(m["free"] for m in models)
    client.patch(S, json={"scope": "system", "set": {"search.semantic": True, "search.embedding_provider": "ollama",
                                                     "search.embedding_model_ollama": "bge-m3:latest"}}, headers=auth)
    _note(client, auth, "ローカル", "Ollama で埋め込み")
    assert app.state.indexer.run_once()["indexed"] == 1
    assert client.get("/api/v1/index/status", headers=auth).json()["dims"] == 4


def test_ollama_unreachable_message(app, client, auth):
    def boom(req):
        raise httpx.ConnectError("refused")
    app.state.http_transport = httpx.MockTransport(boom)
    r = client.post("/api/v1/providers", json={"kind": "ollama"}, headers=auth)
    assert r.status_code == 502 and r.json()["error"]["title"] == "Ollama に接続できません"


def test_backup_includes_vectors(app, client, auth, semantic):
    _note(client, auth, "ベクトル", "バックアップされる")
    semantic.run_once()
    b = client.post("/api/v1/backups", json={}, headers=auth).json()
    client.post("/api/v1/index/rebuild", json={"confirm": True}, headers=auth)
    client.post(f"/api/v1/backups/{b['id']}/restore", json={"confirm": True}, headers=auth)
    tok = client.post("/api/v1/auth/login", json={"username": "admin", "password": "correct-horse-battery"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/v1/index/status", headers=h).json()["indexed"] == 1
    assert client.get("/api/v1/search", params={"q": "ベクトル検索"}, headers=h).json()["mode"] == "hybrid"


def test_thresholds_follow_model():
    from app.knowledge import search
    assert search.thresholds("ollama:bge-m3") == (0.43, 0.06)
    assert search.thresholds("local:BAAI/bge-m3") == (0.43, 0.06)
    assert search.thresholds("fake:v1") == (search.MIN_SIMILARITY, search.RELATIVE_BAND)
    assert search.thresholds(None) == (search.MIN_SIMILARITY, search.RELATIVE_BAND)
