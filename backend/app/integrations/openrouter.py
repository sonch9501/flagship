"""OpenRouter client (OpenAI-compatible). Also used for any custom OpenAI-compatible endpoint.

Only metadata calls are made here (key status, model list). No user content is sent.
"""
from __future__ import annotations

import time

import httpx

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
APP_HEADERS = {"HTTP-Referer": "https://github.com/flagship-knowledge", "X-OpenRouter-Title": "FLAGSHIP", "X-Title": "FLAGSHIP"}

# Model families shown as "recommended" when present in the live catalog (matched by prefix, newest first).
RECOMMENDED_PREFIXES = ("anthropic/claude", "openai/gpt", "google/gemini")


class ProviderError(Exception):
    def __init__(self, code: str, status: int | None = None, detail: str | None = None):
        super().__init__(code)
        self.code, self.status, self.detail = code, status, detail


def _client(timeout: float, proxy: str | None, verify: bool, transport: httpx.BaseTransport | None) -> httpx.Client:
    kw = {"timeout": timeout, "verify": verify, "headers": APP_HEADERS}
    if transport is not None:
        kw["transport"] = transport
    elif proxy:
        kw["proxy"] = proxy
    return httpx.Client(**kw)


def _get(c: httpx.Client, url: str, key: str) -> dict:
    try:
        r = c.get(url, headers={"Authorization": f"Bearer {key}"})
    except httpx.TimeoutException:
        raise ProviderError("provider.timeout") from None
    except httpx.TransportError as e:
        raise ProviderError("provider.unreachable", detail=type(e).__name__) from None
    if r.status_code in (401, 403):
        raise ProviderError("provider.auth_failed", r.status_code)
    if r.status_code == 402:
        raise ProviderError("provider.no_credits", r.status_code)
    if r.status_code == 429:
        raise ProviderError("provider.rate_limited", r.status_code)
    if r.status_code >= 400:
        raise ProviderError("provider.bad_response", r.status_code)
    try:
        return r.json()
    except ValueError:
        raise ProviderError("provider.bad_response", r.status_code) from None


def _per_million(v) -> float | None:
    try:
        return round(float(v) * 1_000_000, 4)
    except (TypeError, ValueError):
        return None


def normalize_models(raw: dict) -> list[dict]:
    out = []
    for m in raw.get("data", []) or []:
        mid = m.get("id")
        if not mid:
            continue
        pr = m.get("pricing") or {}
        out.append({"id": mid, "name": m.get("name") or mid, "context_length": m.get("context_length"),
                    "prompt_per_mtok": _per_million(pr.get("prompt")), "completion_per_mtok": _per_million(pr.get("completion")),
                    "free": str(pr.get("prompt")) in ("0", "0.0") and str(pr.get("completion")) in ("0", "0.0"),
                    "created": m.get("created") or 0})
    # mark one recommended model per family: the newest in the catalog
    for prefix in RECOMMENDED_PREFIXES:
        fam = [m for m in out if m["id"].startswith(prefix) and not m["free"] and ":" not in m["id"]]
        if fam:
            max(fam, key=lambda m: m["created"])["recommended"] = True
    return out


def test_connection(kind: str, base_url: str, key: str, *, timeout: float, proxy: str | None, verify: bool,
                    transport: httpx.BaseTransport | None = None) -> dict:
    t0 = time.perf_counter()
    with _client(timeout, proxy, verify, transport) as c:
        key_info = None
        if kind == "openrouter":
            d = _get(c, f"{base_url}/key", key).get("data") or {}
            key_info = {"label": d.get("label"), "limit": d.get("limit"), "limit_remaining": d.get("limit_remaining"),
                        "usage": d.get("usage"), "usage_monthly": d.get("usage_monthly"), "is_free_tier": d.get("is_free_tier"),
                        "limit_reset": d.get("limit_reset")}
        models = normalize_models(_get(c, f"{base_url}/models", key))
    return {"ok": True, "latency_ms": int((time.perf_counter() - t0) * 1000), "key": key_info, "models_count": len(models)}


def list_models(base_url: str, key: str, *, timeout: float, proxy: str | None, verify: bool,
                transport: httpx.BaseTransport | None = None) -> list[dict]:
    with _client(timeout, proxy, verify, transport) as c:
        return normalize_models(_get(c, f"{base_url}/models", key))
