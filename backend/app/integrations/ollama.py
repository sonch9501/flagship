"""Ollama (local LLM runtime) client. Runs on this Mac; no API key, no data leaves the machine."""
from __future__ import annotations

import time

import httpx

from .openrouter import ProviderError

OLLAMA_BASE = "http://127.0.0.1:11434"
RECOMMENDED_EMBED = ("bge-m3", "nomic-embed-text", "mxbai-embed-large")


def _client(timeout: float, transport: httpx.BaseTransport | None) -> httpx.Client:
    kw = {"timeout": timeout, "trust_env": False}  # local: never route through a proxy
    if transport is not None:
        kw["transport"] = transport
    return httpx.Client(**kw)


def _req(c: httpx.Client, method: str, url: str, **kw) -> dict:
    try:
        r = c.request(method, url, **kw)
    except httpx.TimeoutException:
        raise ProviderError("provider.timeout") from None
    except httpx.TransportError as e:
        raise ProviderError("provider.ollama_unreachable", detail=type(e).__name__) from None
    if r.status_code == 404:
        raise ProviderError("provider.model_missing", r.status_code)
    if r.status_code >= 400:
        raise ProviderError("provider.bad_response", r.status_code)
    try:
        return r.json()
    except ValueError:
        raise ProviderError("provider.bad_response", r.status_code) from None


def normalize_models(raw: dict) -> list[dict]:
    out = []
    for m in raw.get("models", []) or []:
        d = m.get("details") or {}
        caps = m.get("capabilities") or []
        name = m.get("name") or m.get("model")
        if not name:
            continue
        is_embed = "embedding" in caps or "embed" in name or (d.get("family") or "").startswith(("bert", "nomic-bert", "xlm"))
        out.append({"id": name, "name": name, "context_length": d.get("context_length"), "prompt_per_mtok": 0.0,
                    "completion_per_mtok": 0.0, "free": True, "local": True, "size": m.get("size"),
                    "parameter_size": d.get("parameter_size"), "quantization": d.get("quantization_level"),
                    "capabilities": caps or (["embedding"] if is_embed else ["completion"]),
                    "embedding": is_embed, "created": 0})
    for m in out:
        if not m["embedding"] and m.get("size"):
            m["recommended"] = False
    return out


def test_connection(base_url: str, *, timeout: float, transport=None) -> dict:
    t0 = time.perf_counter()
    with _client(timeout, transport) as c:
        ver = _req(c, "GET", f"{base_url}/api/version").get("version")
        models = normalize_models(_req(c, "GET", f"{base_url}/api/tags"))
    return {"ok": True, "latency_ms": int((time.perf_counter() - t0) * 1000), "key": None, "models_count": len(models),
            "version": ver, "embedding_models": [m["id"] for m in models if m["embedding"]]}


def list_models(base_url: str, *, timeout: float, transport=None) -> list[dict]:
    with _client(timeout, transport) as c:
        return normalize_models(_req(c, "GET", f"{base_url}/api/tags"))


def embed(base_url: str, model: str, texts: list[str], *, timeout: float, transport=None) -> list[list[float]]:
    with _client(max(timeout, 120.0), transport) as c:
        d = _req(c, "POST", f"{base_url}/api/embed", json={"model": model, "input": texts, "truncate": True})
    vecs = d.get("embeddings")
    if not isinstance(vecs, list) or len(vecs) != len(texts):
        raise ProviderError("provider.bad_response")
    return vecs


def pull(base_url: str, model: str, *, transport=None, on_progress=None) -> None:
    """Download a model into Ollama (streamed progress)."""
    import json
    with _client(None, transport) as c:  # no timeout: large downloads
        try:
            with c.stream("POST", f"{base_url}/api/pull", json={"model": model, "stream": True}) as r:
                if r.status_code >= 400:
                    raise ProviderError("provider.model_missing" if r.status_code == 404 else "provider.bad_response", r.status_code)
                for line in r.iter_lines():
                    if not line:
                        continue
                    ev = json.loads(line)
                    if ev.get("error"):
                        raise ProviderError("provider.model_missing", detail=str(ev["error"])[:200])
                    if on_progress:
                        on_progress(ev)
        except httpx.TransportError as e:
            raise ProviderError("provider.ollama_unreachable", detail=type(e).__name__) from None
