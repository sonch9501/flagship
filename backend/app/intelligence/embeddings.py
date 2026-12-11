"""Embedding backends: this Mac (fastembed / ONNX), Ollama (local), or OpenRouter (cloud).

All return L2-normalised float vectors so cosine similarity == dot product and sqlite-vec L2 distance is monotonic.
"""
from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..integrations import ollama, openrouter

LOCAL_MODELS = {
    # model id → (dims, max characters per chunk that still fit the model's token window for Japanese)
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2": (384, 300),
    "sentence-transformers/paraphrase-multilingual-mpnet-base-v2": (768, 300),
    "intfloat/multilingual-e5-large": (1024, 900),
}


class EmbeddingError(Exception):
    def __init__(self, code: str, detail: str | None = None):
        super().__init__(code)
        self.code, self.detail = code, detail


def _norm(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [float(x) / n for x in v]


@dataclass
class Embedder:
    provider: str          # local | ollama | openrouter
    model: str
    max_chars: int
    signature: str         # provider:model — stored with the index so a change triggers a rebuild

    def embed(self, texts: list[str], *, query: bool = False) -> list[list[float]]:
        raise NotImplementedError


class LocalEmbedder(Embedder):
    _lock = threading.Lock()
    _cache: dict = {}

    def __init__(self, model: str, cache_dir: Path):
        dims, max_chars = LOCAL_MODELS.get(model, (None, 300))
        super().__init__("local", model, max_chars, f"local:{model}")
        self.cache_dir = cache_dir

    def _model(self):
        with self._lock:
            m = self._cache.get(self.model)
            if m is None:
                try:
                    from fastembed import TextEmbedding
                except ImportError:
                    raise EmbeddingError("index.local_unavailable") from None
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                try:
                    m = TextEmbedding(self.model, cache_dir=str(self.cache_dir))
                except Exception as e:  # noqa: BLE001 — download/network failure
                    raise EmbeddingError("index.model_download_failed", type(e).__name__) from None
                self._cache[self.model] = m
            return m

    def embed(self, texts, *, query=False):
        m = self._model()
        prefix = "query: " if (query and "e5" in self.model) else ("passage: " if "e5" in self.model else "")
        return [_norm(list(v)) for v in m.embed([prefix + t for t in texts], batch_size=16)]


class OllamaEmbedder(Embedder):
    def __init__(self, model: str, base_url: str, timeout: float, transport=None):
        super().__init__("ollama", model, 1500, f"ollama:{model}")
        self.base_url, self.timeout, self.transport = base_url.rstrip("/"), timeout, transport

    def embed(self, texts, *, query=False):
        try:
            return [_norm(v) for v in ollama.embed(self.base_url, self.model, texts, timeout=self.timeout, transport=self.transport)]
        except openrouter.ProviderError as e:
            raise EmbeddingError(e.code, e.detail) from None


class OpenRouterEmbedder(Embedder):
    def __init__(self, model: str, base_url: str, key: str, net: dict):
        super().__init__("openrouter", model, 2000, f"openrouter:{model}")
        self.base_url, self.key, self.net = base_url.rstrip("/"), key, net

    def embed(self, texts, *, query=False):
        kw = {"timeout": max(self.net["timeout"], 60.0), "verify": self.net["verify"],
              "headers": {**openrouter.APP_HEADERS, "Authorization": f"Bearer {self.key}"}}
        if self.net.get("transport") is not None:
            kw["transport"] = self.net["transport"]
        elif self.net.get("proxy"):
            kw["proxy"] = self.net["proxy"]
        try:
            with httpx.Client(**kw) as c:
                r = c.post(f"{self.base_url}/embeddings", json={"model": self.model, "input": texts})
        except httpx.TransportError:
            raise EmbeddingError("provider.unreachable") from None
        if r.status_code in (401, 403):
            raise EmbeddingError("provider.auth_failed")
        if r.status_code == 402:
            raise EmbeddingError("provider.no_credits")
        if r.status_code >= 400:
            raise EmbeddingError("provider.bad_response", str(r.status_code))
        data = sorted(r.json().get("data", []), key=lambda d: d.get("index", 0))
        if len(data) != len(texts):
            raise EmbeddingError("provider.bad_response")
        return [_norm(d["embedding"]) for d in data]
