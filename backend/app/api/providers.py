"""AI provider connections (OpenRouter first; custom OpenAI-compatible endpoints also accepted)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.db import Provider, utcnow
from ..core.errors import FlagshipError
from ..integrations import ollama, openrouter
from ..security import audit
from ..security.deps import Principal, current_principal, get_db, require_admin
from ..security.vault import hint

router = APIRouter(prefix="/providers", tags=["providers"])

CATALOG = {
    "openrouter": {
        "kind": "openrouter", "name": "OpenRouter", "base_url": openrouter.OPENROUTER_BASE,
        "key_url": "https://openrouter.ai/settings/keys", "docs_url": "https://openrouter.ai/docs",
        "key_prefix": "sk-or-", "supports_key_status": True,
    },
    "ollama": {
        "kind": "ollama", "name": "Ollama", "base_url": "http://127.0.0.1:11434",
        "key_url": None, "docs_url": "https://ollama.com/library", "key_prefix": None, "supports_key_status": False,
        "local": True,
    },
    "openai_compatible": {
        "kind": "openai_compatible", "name": "OpenAI互換エンドポイント", "base_url": "",
        "key_url": None, "docs_url": None, "key_prefix": None, "supports_key_status": False,
    },
}


Kind = Literal["openrouter", "ollama", "openai_compatible"]


class ProviderIn(BaseModel):
    kind: Kind = "openrouter"
    name: str | None = Field(default=None, max_length=100)
    base_url: str | None = Field(default=None, max_length=300, pattern=r"^https?://")
    api_key: str | None = Field(default=None, min_length=8, max_length=512)  # not used by Ollama
    default_model: str | None = Field(default=None, max_length=200)
    test: bool = True  # test before saving; nothing is stored if the key does not work


class ProviderPatch(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    api_key: str | None = Field(default=None, min_length=8, max_length=512)
    default_model: str | None = Field(default=None, max_length=200)
    enabled: bool | None = None


class KeyTest(BaseModel):
    kind: Kind = "openrouter"
    base_url: str | None = Field(default=None, max_length=300, pattern=r"^https?://")
    api_key: str | None = Field(default=None, min_length=8, max_length=512)


class PullRequest(BaseModel):
    model: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9._:/-]+$")


def _base(request: Request, kind: str, given: str | None) -> str:
    if kind == "openrouter":
        return (given or request.app.state.config.openrouter_base_url).rstrip("/")
    if kind == "ollama":
        return (given or request.app.state.config.ollama_base_url).rstrip("/")
    return (given or "").rstrip("/")


def _net(request: Request, db: Session, p: Principal | None = None) -> dict:
    return net_settings(request.app, db)


def net_settings(app, db: Session) -> dict:
    v = lambda k: app.state.settings_service.resolve_system_value(db, k)  # noqa: E731
    proxy = v("network.proxy_url")
    if proxy:  # proxy password is an encrypted secret setting; injected only into the in-memory URL
        pw = app.state.settings_service.secret_value(db, "network.proxy_password")
        if pw and "@" not in proxy:
            from urllib.parse import quote
            scheme, rest = proxy.split("://", 1)
            proxy = f"{scheme}://:{quote(pw, safe='')}@{rest}"
    return {"timeout": float(v("network.timeout_sec")), "proxy": proxy, "verify": bool(v("network.tls_verify")),
            "transport": getattr(app.state, "http_transport", None)}


def _test(kind: str, base: str, key: str | None, net: dict) -> dict:
    if kind == "ollama":
        return ollama.test_connection(base, timeout=min(net["timeout"], 10.0), transport=net["transport"])
    if not key:
        raise openrouter.ProviderError("provider.auth_failed")
    return openrouter.test_connection(kind, base, key, **net)


def _models(kind: str, base: str, key: str | None, net: dict) -> list[dict]:
    if kind == "ollama":
        return ollama.list_models(base, timeout=min(net["timeout"], 10.0), transport=net["transport"])
    return openrouter.list_models(base, key, **net)


def _public(pr: Provider) -> dict:
    return {"id": pr.id, "kind": pr.kind, "name": pr.name, "base_url": pr.base_url, "api_key_hint": pr.api_key_hint,
            "default_model": pr.default_model, "enabled": pr.enabled,
            "last_test_at": pr.last_test_at.isoformat() if pr.last_test_at else None, "last_test_ok": pr.last_test_ok,
            "key_url": CATALOG[pr.kind]["key_url"], "local": pr.kind == "ollama"}


def _get(db: Session, pid: int) -> Provider:
    pr = db.get(Provider, pid)
    if pr is None:
        raise FlagshipError("not_found", 404)
    return pr


def _raise(e: openrouter.ProviderError) -> None:
    raise FlagshipError(e.code, 502 if e.code in ("provider.unreachable", "provider.ollama_unreachable", "provider.bad_response") else
                        504 if e.code == "provider.timeout" else 422,
                        detail={"upstream_status": e.status, "error": e.detail}, retryable=e.code != "provider.auth_failed")


def _key(request: Request, pr: Provider) -> str | None:
    if pr.kind == "ollama":
        return None
    k = request.app.state.vault.decrypt(pr.api_key_enc)
    if not k:
        raise FlagshipError("provider.key_unreadable", 409)
    return k


@router.get("/catalog")
def catalog(p: Principal = Depends(current_principal)):
    return {"items": list(CATALOG.values())}


@router.get("")
def list_providers(db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    return {"items": [_public(x) for x in db.query(Provider).order_by(Provider.id)]}


@router.post("/test-key")
def test_key(body: KeyTest, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require_admin)):
    """Test a key before saving it (setup wizard). The key is not stored."""
    base = _base(request, body.kind, body.base_url)
    if not base:
        raise FlagshipError("request.invalid", 422, detail={"base_url": "required"})
    try:
        return _test(body.kind, base, (body.api_key or "").strip() or None, _net(request, db, p))
    except openrouter.ProviderError as e:
        _raise(e)


@router.post("", status_code=201)
def add_provider(body: ProviderIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require_admin)):
    base = _base(request, body.kind, body.base_url)
    if not base:
        raise FlagshipError("request.invalid", 422, detail={"base_url": "required"})
    key = (body.api_key or "").strip()
    if body.kind != "ollama" and not key:
        raise FlagshipError("request.invalid", 422, detail={"api_key": "required"})
    result = None
    if body.test:
        try:
            result = _test(body.kind, base, key or None, _net(request, db, p))
        except openrouter.ProviderError as e:
            audit.record(db, actor=p.name, client=p.client, action="provider.add", outcome="failed",
                         detail={"kind": body.kind, "reason": e.code})
            db.commit()
            _raise(e)
    pr = Provider(kind=body.kind, name=body.name or CATALOG[body.kind]["name"], base_url=base,
                  api_key_enc=request.app.state.vault.encrypt(key) if key else "", api_key_hint=hint(key) if key else "",
                  default_model=body.default_model or "", last_test_at=utcnow() if result else None,
                  last_test_ok=True if result else None)
    db.add(pr)
    db.flush()
    audit.record(db, actor=p.name, client=p.client, action="provider.add", target=f"provider:{pr.id}",
                 detail={"kind": pr.kind, "base_url": base})
    return {**_public(pr), "test": result}


@router.patch("/{pid}")
def update_provider(pid: int, body: ProviderPatch, request: Request, db: Session = Depends(get_db),
                    p: Principal = Depends(require_admin)):
    pr = _get(db, pid)
    changed = []
    if body.api_key:
        try:
            _test(pr.kind, pr.base_url, body.api_key.strip(), _net(request, db, p))
        except openrouter.ProviderError as e:
            _raise(e)
        pr.api_key_enc = request.app.state.vault.encrypt(body.api_key.strip())
        pr.api_key_hint = hint(body.api_key)
        pr.last_test_at, pr.last_test_ok = utcnow(), True
        changed.append("api_key")
    for f in ("name", "default_model", "enabled"):
        v = getattr(body, f)
        if v is not None and v != getattr(pr, f):
            setattr(pr, f, v)
            changed.append(f)
    pr.updated_at = utcnow()
    audit.record(db, actor=p.name, client=p.client, action="provider.update", target=f"provider:{pr.id}",
                 detail={"fields": changed})
    return _public(pr)


@router.delete("/{pid}")
def delete_provider(pid: int, confirm: bool = False, db: Session = Depends(get_db), p: Principal = Depends(require_admin)):
    pr = _get(db, pid)
    if not confirm:
        raise FlagshipError("settings.confirmation_required", 409, detail={"provider": pr.name})
    db.delete(pr)
    audit.record(db, actor=p.name, client=p.client, action="provider.remove", target=f"provider:{pid}")
    return {"deleted": True}


@router.post("/{pid}/test")
def test_provider(pid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    pr = _get(db, pid)
    try:
        result = _test(pr.kind, pr.base_url, _key(request, pr), _net(request, db, p))
        pr.last_test_ok = True
    except openrouter.ProviderError as e:
        pr.last_test_at, pr.last_test_ok = utcnow(), False
        audit.record(db, actor=p.name, client=p.client, action="provider.test", target=f"provider:{pid}",
                     outcome="failed", detail={"reason": e.code})
        db.commit()
        _raise(e)
    pr.last_test_at = utcnow()
    audit.record(db, actor=p.name, client=p.client, action="provider.test", target=f"provider:{pid}")
    return result


@router.get("/{pid}/models")
def provider_models(pid: int, request: Request, q: str | None = Query(None, max_length=100), free_only: bool = False,
                    db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    pr = _get(db, pid)
    cache = request.app.state.model_cache
    import time
    hit = cache.get(pid)
    if hit and time.time() - hit[0] < 600:
        models = hit[1]
    else:
        try:
            models = _models(pr.kind, pr.base_url, _key(request, pr), _net(request, db, p))
        except openrouter.ProviderError as e:
            _raise(e)
        cache[pid] = (time.time(), models)
    if q:
        ql = q.lower()
        models = [m for m in models if ql in m["id"].lower() or ql in m["name"].lower()]
    if free_only:
        models = [m for m in models if m["free"]]
    models = sorted(models, key=lambda m: (not m.get("recommended"), -int(m["created"] or 0), m["id"]))
    return {"provider": pr.id, "default_model": pr.default_model, "total": len(models), "items": models}


@router.post("/{pid}/pull", status_code=202)
def pull_model(pid: int, body: PullRequest, request: Request, db: Session = Depends(get_db),
               p: Principal = Depends(require_admin)):
    """Ask Ollama to download a model (runs in the background; poll GET /providers/{pid}/pull)."""
    pr = _get(db, pid)
    if pr.kind != "ollama":
        raise FlagshipError("request.invalid", 422, detail={"reason": "pull is only available for Ollama"})
    jobs = request.app.state.pull_jobs
    job = jobs.get(pid)
    if job and job["state"] == "running":
        return job
    job = {"model": body.model, "state": "running", "status": "starting", "completed": 0, "total": 0, "error": None}
    jobs[pid] = job
    transport = getattr(request.app.state, "http_transport", None)
    cache = request.app.state.model_cache
    indexer = getattr(request.app.state, "indexer", None)

    def run():
        def prog(ev):
            job["status"] = ev.get("status", "")
            if ev.get("total"):
                job["total"], job["completed"] = ev["total"], ev.get("completed", 0)
        try:
            ollama.pull(pr.base_url, body.model, transport=transport, on_progress=prog)
            job["state"] = "done"
            cache.pop(pid, None)
            if indexer:
                indexer.kick()
        except openrouter.ProviderError as e:
            job["state"], job["error"] = "failed", e.code
    import threading
    threading.Thread(target=run, daemon=True, name=f"ollama-pull-{pid}").start()
    audit.record(db, actor=p.name, client=p.client, action="provider.pull", target=f"provider:{pid}", detail={"model": body.model})
    return job


@router.get("/{pid}/pull")
def pull_status(pid: int, request: Request, p: Principal = Depends(current_principal)):
    return request.app.state.pull_jobs.get(pid) or {"state": "idle"}
