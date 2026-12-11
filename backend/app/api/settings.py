from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..core.i18n import catalog, pick_language
from ..security.deps import Principal, current_principal, get_db
from .schemas import SettingsExport, SettingsImport, SettingsPatch, SettingsReset, SettingsRollback

router = APIRouter(prefix="/settings", tags=["settings"])


def _svc(request: Request):
    return request.app.state.settings_service


@router.get("/schema")
def get_schema(request: Request, p: Principal = Depends(current_principal)):
    reg = request.app.state.registry
    lang = pick_language(request.headers.get("accept-language"))
    cat = catalog(request.app.state.config.shared_dir, lang)
    return {"schema_version": reg.schema_version, "language": lang,
            "categories": [{**c, "label": cat["categories"].get(c["id"], c["id"])} for c in reg.categories],
            "scopes": [{"id": s, "label": cat["scopes"][s]} for s in ("system", "user", "device")],
            "modes": [{"id": m, "label": cat["modes"][m]} for m in ("essential", "professional", "expert")],
            "effects": cat["effects"],
            "settings": [{**d.public(), **cat["settings"].get(k, {})} for k, d in reg.settings.items()]}


@router.get("")
def list_settings(request: Request, mode: str = "essential", scope: str | None = None,
                  category: str | None = None, q: str | None = Query(default=None, max_length=100),
                  db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    lang = pick_language(request.headers.get("accept-language"))
    texts = catalog(request.app.state.config.shared_dir, lang)["settings"]
    return _svc(request).list(db, p, mode=mode, scope=scope,
                              category=category, query=q, lang_settings=texts)


@router.patch("")
def patch_settings(body: SettingsPatch, request: Request, db: Session = Depends(get_db),
                   p: Principal = Depends(current_principal)):
    res = _svc(request).apply(db, p, scope=body.scope, changes=body.set,
                               unset=body.unset, locks=body.lock, confirm=body.confirm,
                               base_version=body.base_version, reason=body.reason)
    if getattr(request.app.state, "indexer", None) and any(k.startswith(("search.", "rag.")) for k in [*body.set, *body.unset]):
        request.app.state.indexer.kick()
    return res


@router.post("/validate")
def validate_settings(body: SettingsPatch, request: Request, db: Session = Depends(get_db),
                      p: Principal = Depends(current_principal)):
    return _svc(request).plan(db, p, scope=body.scope, changes=body.set,
                              unset=body.unset, locks=body.lock)


@router.post("/reset")
def reset_settings(body: SettingsReset, request: Request, db: Session = Depends(get_db),
                   p: Principal = Depends(current_principal)):
    return _svc(request).reset(db, p, scope=body.scope, keys=body.keys,
                               confirm=body.confirm)


@router.get("/history")
def settings_history(request: Request, limit: int = 50, db: Session = Depends(get_db),
                     p: Principal = Depends(current_principal)):
    return {"items": _svc(request).history(db, p, limit=limit)}


@router.post("/export")
def export_settings(body: SettingsExport, request: Request, db: Session = Depends(get_db),
                    p: Principal = Depends(current_principal)):
    return _svc(request).export(db, p, scope=body.scope)


@router.post("/import")
def import_settings(body: SettingsImport, request: Request, db: Session = Depends(get_db),
                    p: Principal = Depends(current_principal)):
    return _svc(request).import_(db, p, document=body.document, scope=body.scope,
                                 confirm=body.confirm, dry_run=body.dry_run)


@router.post("/rollback")
def rollback_settings(body: SettingsRollback, request: Request, db: Session = Depends(get_db),
                      p: Principal = Depends(current_principal)):
    return _svc(request).rollback(db, p, version=body.version, confirm=body.confirm, dry_run=body.dry_run)
