"""Client-local configuration (server URL, device id, appearance). Shared settings live in FLAGSHIP Core."""
from __future__ import annotations

import json
import os
import platform
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

DEFAULT_SERVER = "http://127.0.0.1:8000"


def config_dir() -> Path:
    env = os.environ.get("FLAGSHIP_CONFIG_DIR")
    if env:
        return Path(env)
    if platform.system() == "Windows":
        return Path(os.environ.get("APPDATA", Path.home())) / "FLAGSHIP"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "flagship"


@dataclass
class Profile:
    name: str
    server: str
    device_id: str


def _path() -> Path:
    return config_dir() / "config.json"


def _load() -> dict:
    p = _path()
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
    return {}


def _save(data: dict) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def _default_device_id() -> str:
    host = re.sub(r"[^A-Za-z0-9_.-]", "-", platform.node() or "device")[:40]
    return f"{host}-{uuid.uuid4().hex[:6]}"


def load_profile(name: str | None, server_override: str | None) -> Profile:
    name = name or os.environ.get("FLAGSHIP_PROFILE") or "default"
    data = _load()
    prof = data.get("profiles", {}).get(name, {})
    server = server_override or os.environ.get("FLAGSHIP_SERVER") or prof.get("server") or DEFAULT_SERVER
    device = prof.get("device_id")
    if not device:
        device = _default_device_id()
        save_profile(name, server=prof.get("server") or server, device_id=device)
    return Profile(name=name, server=server.rstrip("/"), device_id=device)


def save_profile(name: str, *, server: str | None = None, device_id: str | None = None) -> None:
    data = _load()
    prof = data.setdefault("profiles", {}).setdefault(name, {})
    if server:
        prof["server"] = server.rstrip("/")
    if device_id:
        prof["device_id"] = device_id
    _save(data)
