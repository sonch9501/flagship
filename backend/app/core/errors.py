"""User-facing error model: what happened / why / how to fix / retry / (expert) technical detail.

Stack traces, credentials and other internals are never placed in responses.
"""
from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .i18n import catalog, pick_language

log = logging.getLogger("flagship.errors")


class FlagshipError(Exception):
    def __init__(self, code: str, status: int = 400, *, detail: dict | None = None, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.status = status
        self.detail = detail or {}
        self.retryable = retryable


def _body(request: Request, code: str, status: int, detail: dict | None, retryable: bool) -> dict:
    cfg = request.app.state.config
    lang = pick_language(request.headers.get("accept-language"))
    msgs = catalog(cfg.shared_dir, lang)["errors"]
    m = msgs.get(code) or msgs["internal"]
    err = {
        "code": code,
        "status": status,
        "title": m["title"],
        "cause": m["cause"],
        "resolution": m["resolution"],
        "retryable": retryable,
        "request_id": getattr(request.state, "request_id", None),
    }
    # Technical detail is only returned when the client asks for it (Expert mode / --verbose).
    if detail and request.headers.get("x-flagship-detail") == "1":
        err["detail"] = detail
    return {"error": err}


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def _request_id(request: Request, call_next):
        request.state.request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        response = await call_next(request)
        response.headers["x-request-id"] = request.state.request_id
        return response

    @app.exception_handler(FlagshipError)
    async def _fe(request: Request, exc: FlagshipError):
        return JSONResponse(_body(request, exc.code, exc.status, exc.detail, exc.retryable), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _rv(request: Request, exc: RequestValidationError):
        detail = {"fields": [{"loc": list(e.get("loc", [])), "msg": e.get("msg")} for e in exc.errors()]}
        return JSONResponse(_body(request, "request.invalid", 422, detail, False), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        code = {401: "auth.required", 403: "auth.forbidden", 404: "not_found"}.get(exc.status_code, "request.invalid")
        return JSONResponse(_body(request, code, exc.status_code, None, False), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.exception("unhandled error request_id=%s", getattr(request.state, "request_id", None))
        return JSONResponse(_body(request, "internal", 500, None, True), status_code=500)
