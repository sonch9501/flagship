from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.i18n import catalog, pick_language
from ..core.version import APP_VERSION
from ..diagnostics import service as diag
from ..security import audit
from ..security.deps import Principal, current_principal, get_db
from .setup import is_initialized

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    """Unauthenticated liveness/readiness probe. Returns no configuration details."""
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    return {"status": "ok" if db_ok else "error", "version": APP_VERSION, "checks": {"database": db_ok}}


@router.get("/info")
def info(request: Request, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    st = request.app.state
    return diag.system_info(initialized=is_initialized(db), started_at=st.started_at, build=st.config.build)


@router.post("/diagnostics")
def diagnostics(request: Request, format: str = "json", db: Session = Depends(get_db),
                p: Principal = Depends(current_principal)):
    st = request.app.state
    lang = pick_language(request.headers.get("accept-language"))
    eff = st.settings_service.resolve(db, p)
    report = diag.run(db, data_dir=st.config.data_dir, settings=eff, lang=lang, started_at=st.started_at,
                      include_detail=request.headers.get("x-flagship-detail") == "1",
                      backup_error=getattr(st, "backup_last_error", None),
                      index_status=st.indexer.status(db) if getattr(st, "indexer", None) else None)
    audit.record(db, actor=p.name, client=p.client, action="system.diagnostics", detail={"overall": report["overall"]})
    if format == "text":
        labels = catalog(st.config.shared_dir, lang)["diagnostics"]["status"]
        return PlainTextResponse(diag.to_text(report, labels))
    return report


errors_router = APIRouter(prefix="/errors", tags=["system"])


@errors_router.get("/{code}")
def error_message(code: str, request: Request):
    """Localized plain-language text for an error code (used to explain background failures)."""
    cat = catalog(request.app.state.config.shared_dir, pick_language(request.headers.get("accept-language")))["errors"]
    m = cat.get(code)
    if m is None:
        from ..core.errors import FlagshipError
        raise FlagshipError("not_found", 404)
    return {"code": code, **m}
