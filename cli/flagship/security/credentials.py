"""Credential storage. Tokens go to the OS keychain (macOS Keychain, Windows Credential Manager,
Secret Service on Linux) via `keyring`. Never stored in shell history, argv or plain config.

FLAGSHIP_TOKEN may be supplied for CI / non-interactive automation.
If no keychain backend exists, a 0600 file fallback is used and a warning is emitted.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from ..config.profile import config_dir

SERVICE = "flagship"


def _account(profile: str, server: str) -> str:
    return f"{profile}@{server}"


def _keyring():
    try:
        import keyring
        from keyring.backends import fail

        kr = keyring.get_keyring()
        if isinstance(kr, fail.Keyring) or "fail" in type(kr).__module__ or "null" in type(kr).__module__.lower():
            return None
        return keyring
    except Exception:  # noqa: BLE001
        return None


def _fallback_path() -> Path:
    return config_dir() / "credentials.json"


def _fallback_load() -> dict:
    p = _fallback_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _fallback_save(data: dict) -> None:
    p = _fallback_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)


def get_token(profile: str, server: str) -> str | None:
    env = os.environ.get("FLAGSHIP_TOKEN")
    if env:
        return env.strip()
    kr = _keyring()
    if kr:
        try:
            return kr.get_password(SERVICE, _account(profile, server))
        except Exception:  # noqa: BLE001
            pass
    return _fallback_load().get(_account(profile, server))


def set_token(profile: str, server: str, token: str) -> str:
    """Returns the storage backend used: 'keychain' or 'file'."""
    kr = _keyring()
    if kr:
        try:
            kr.set_password(SERVICE, _account(profile, server), token)
            return "keychain"
        except Exception:  # noqa: BLE001
            pass
    data = _fallback_load()
    data[_account(profile, server)] = token
    _fallback_save(data)
    return "file"


def delete_token(profile: str, server: str) -> None:
    kr = _keyring()
    if kr:
        try:
            kr.delete_password(SERVICE, _account(profile, server))
        except Exception:  # noqa: BLE001
            pass
    data = _fallback_load()
    if data.pop(_account(profile, server), None) is not None:
        _fallback_save(data)
