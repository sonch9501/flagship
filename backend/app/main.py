"""FLAGSHIP Core entrypoint: `uvicorn app.main:app` (from backend/)."""
from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import auth, backups, index, knowledge, providers, settings, setup, system
from .configuration.registry import Registry
from .configuration.service import SettingsService
from .core import errors
from .core.config import CoreConfig, get_config
from .core.db import Base, make_engine, make_sessionmaker
from .core.version import APP_VERSION
from .knowledge import search
from .knowledge.vectors import Indexer
from .security.vault import Vault

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app(config: CoreConfig | None = None) -> FastAPI:
    cfg = config or get_config()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async def loop():
            while True:
                await asyncio.sleep(60)
                try:
                    await asyncio.to_thread(backups.run_scheduled, app)
                except Exception:  # noqa: BLE001
                    logging.getLogger("flagship.backup").exception("scheduler tick failed")
                await asyncio.sleep(540)
        task = asyncio.create_task(loop())
        app.state.indexer.start()
        yield
        task.cancel()
        app.state.indexer.shutdown()

    app = FastAPI(title="FLAGSHIP Core", version=APP_VERSION, docs_url="/api/docs", openapi_url="/api/openapi.json",
                  lifespan=lifespan)
    engine = make_engine(cfg.effective_database_url)
    Base.metadata.create_all(engine)  # additive schema; Alembic migrations once columns start changing
    search.install(engine)
    registry = Registry(cfg.shared_dir / "schemas" / "settings.registry.json")
    app.state.config = cfg
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.registry = registry
    app.state.started_at = time.time()
    app.state.vault = Vault(cfg.data_dir)
    app.state.vault.encrypt("init")  # create data/vault.key (0600) on first start
    app.state.settings_service = SettingsService(registry, app.state.vault)
    app.state.model_cache = {}
    app.state.backup_last_error = None
    app.state.pull_jobs = {}
    app.state.embedder_override = None
    app.state.indexer = Indexer(app)
    app.state.http_transport = None  # tests inject an httpx.MockTransport
    errors.install(app)

    api = APIRouter(prefix="/api/v1")
    for r in (setup.router, auth.router, settings.router, system.router, knowledge.router, providers.router, backups.router, index.router,
              system.errors_router):
        api.include_router(r)
    app.include_router(api)

    _mount_web(app, cfg.web_dir)

    with app.state.sessionmaker() as db:
        app.state.setup_token = setup.ensure_setup_token(db, cfg.data_dir)
        app.state.settings_service.encrypt_legacy_secrets(db)
    return app


CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "connect-src 'self'; font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def _mount_web(app: FastAPI, web_dir: Path) -> None:
    """Serve FLAGSHIP Liquid (built SPA) from the same origin as the API."""
    @app.middleware("http")
    async def _security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if not request.url.path.startswith("/api/"):
            response.headers.setdefault("Content-Security-Policy", CSP)
            response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    index = web_dir / "index.html"
    if not index.exists():
        return
    if (web_dir / "assets").exists():
        app.mount("/assets", StaticFiles(directory=web_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            from .core.errors import FlagshipError
            raise FlagshipError("not_found", 404)
        candidate = (web_dir / path).resolve()
        if path and candidate.is_file() and web_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


def get_app() -> FastAPI:
    """Factory for uvicorn: `uvicorn --factory app.main:get_app` (run from backend/)."""
    return create_app()
