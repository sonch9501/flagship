"""HTTP client for FLAGSHIP Core. The CLI never touches the database directly."""
from __future__ import annotations

import json
from typing import Any, Iterator

import httpx

from .. import __version__
from .. import exit_codes as ec


class CliError(Exception):
    def __init__(self, exit_code: int, code: str, title: str, cause: str = "", resolution: str = "",
                 detail: Any = None, status: int | None = None):
        super().__init__(title)
        self.exit_code, self.code, self.title = exit_code, code, title
        self.cause, self.resolution, self.detail, self.status = cause, resolution, detail, status

    def to_dict(self) -> dict:
        d = {"code": self.code, "title": self.title, "cause": self.cause, "resolution": self.resolution,
             "exit_code": self.exit_code}
        if self.status:
            d["status"] = self.status
        if self.detail is not None:
            d["detail"] = self.detail
        return d


_EXIT_BY_CODE = {
    "auth.required": ec.AUTH, "auth.invalid_credentials": ec.AUTH, "auth.forbidden": ec.AUTH,
    "setup.invalid_token": ec.AUTH, "setup.required": ec.VALIDATION, "setup.already_initialized": ec.VALIDATION,
    "not_found": ec.NOT_FOUND, "settings.unknown_key": ec.NOT_FOUND,
}


def _exit_for(code: str, status: int) -> int:
    if code in _EXIT_BY_CODE:
        return _EXIT_BY_CODE[code]
    if status in (401, 403):
        return ec.AUTH
    if 400 <= status < 500:
        return ec.VALIDATION
    return ec.ERROR


LOCAL_MSG = {
    "ja": {
        "connection.failed": ("サーバーに接続できません", "サーバーが起動していないか、接続先アドレスが正しくない可能性があります。",
                              "接続先（--server）を確認し、flagship doctor で診断してください。"),
        "connection.timeout": ("応答がありません", "サーバーの応答に時間がかかっています。", "しばらくしてから再試行するか、--timeout を長くしてください。"),
        "auth.required": ("ログインが必要です", "このプロファイルではまだログインしていません。", "flagship login を実行してください。"),
        "response.invalid": ("サーバーの応答を読み取れません", "接続先がFLAGSHIP Coreではない可能性があります。", "接続先（--server）を確認してください。"),
    },
    "en": {
        "connection.failed": ("Cannot reach server", "Server may be down or the address is wrong.", "Check --server and run flagship doctor."),
        "connection.timeout": ("No response", "The server took too long.", "Retry or increase --timeout."),
        "auth.required": ("Sign-in required", "This profile is not signed in.", "Run flagship login."),
        "response.invalid": ("Unreadable response", "The server may not be FLAGSHIP Core.", "Check --server."),
    },
}


def local_error(lang: str, code: str, exit_code: int, detail: Any = None) -> CliError:
    t, c, r = LOCAL_MSG.get(lang, LOCAL_MSG["ja"])[code]
    return CliError(exit_code, code, t, c, r, detail)


class ApiClient:
    def __init__(self, server: str, *, token: str | None, device_id: str, lang: str = "ja", timeout: float = 30.0,
                 verbose: bool = False, client: str = "cli", transport_client: httpx.Client | None = None):
        self.server, self.lang, self.verbose = server, lang, verbose
        self.headers = {"User-Agent": f"flagship-cli/{__version__}", "X-Flagship-Client": client,
                        "X-Flagship-Device": device_id, "Accept-Language": lang}
        if verbose:
            self.headers["X-Flagship-Detail"] = "1"
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        # transport_client lets tests inject FastAPI's TestClient (an httpx.Client) without a network.
        self._http = transport_client or httpx.Client(base_url=server, timeout=timeout, verify=True)

    @property
    def authenticated(self) -> bool:
        return "Authorization" in self.headers

    def set_token(self, token: str) -> None:
        self.headers["Authorization"] = f"Bearer {token}"

    def request(self, method: str, path: str, *, json_body: Any = None, params: dict | None = None,
                headers: dict | None = None, raw: bool = False, files: dict | None = None, data: dict | None = None,
                binary: bool = False):
        url = f"/api/v1{path}"
        try:
            r = self._http.request(method, url, json=json_body, params=params, files=files, data=data,
                                   headers={**self.headers, **(headers or {})})
        except httpx.TimeoutException as e:
            raise local_error(self.lang, "connection.timeout", ec.CONNECTION,
                              {"error": type(e).__name__} if self.verbose else None) from e
        except httpx.TransportError as e:
            raise local_error(self.lang, "connection.failed", ec.CONNECTION,
                              {"error": type(e).__name__, "server": self.server} if self.verbose else None) from e
        if r.status_code >= 400:
            try:
                err = r.json()["error"]
            except (ValueError, KeyError, TypeError):
                raise local_error(self.lang, "response.invalid", ec.ERROR, {"status": r.status_code}) from None
            raise CliError(_exit_for(err.get("code", ""), r.status_code), err.get("code", "unknown"),
                           err.get("title", ""), err.get("cause", ""), err.get("resolution", ""),
                           err.get("detail"), r.status_code)
        if binary:
            return r.content
        if raw:
            return r.text
        try:
            return r.json()
        except ValueError:
            raise local_error(self.lang, "response.invalid", ec.ERROR) from None

    def get(self, path: str, **kw):
        return self.request("GET", path, **kw)

    def post(self, path: str, **kw):
        return self.request("POST", path, **kw)

    def patch(self, path: str, **kw):
        return self.request("PATCH", path, **kw)

    def delete(self, path: str, **kw):
        return self.request("DELETE", path, **kw)

    def stream_sse(self, path: str, json_body: Any = None) -> Iterator[dict]:
        """Server-Sent Events reader used by chat/ask streaming (Phase 5)."""
        with self._http.stream("POST", f"/api/v1{path}", json=json_body,
                               headers={**self.headers, "Accept": "text/event-stream"}) as r:
            if r.status_code >= 400:
                r.read()
                err = r.json().get("error", {})
                raise CliError(_exit_for(err.get("code", ""), r.status_code), err.get("code", "unknown"),
                               err.get("title", ""), err.get("cause", ""), err.get("resolution", ""))
            event, data = "message", []
            for line in r.iter_lines():
                if not line:
                    if data:
                        payload = "\n".join(data)
                        try:
                            yield {"event": event, "data": json.loads(payload)}
                        except ValueError:
                            yield {"event": event, "data": payload}
                    event, data = "message", []
                elif line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())

    def close(self) -> None:
        self._http.close()
