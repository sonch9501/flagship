from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Scope = Literal["system", "user", "device"]


class SettingsPatch(BaseModel):
    scope: Scope = "user"
    set: dict[str, Any] = Field(default_factory=dict)
    unset: list[str] = Field(default_factory=list)
    lock: dict[str, bool] = Field(default_factory=dict, description="admin only")
    confirm: bool = False
    base_version: int | None = None
    reason: str = ""


class SettingsReset(BaseModel):
    scope: Scope = "user"
    keys: list[str] | None = None
    confirm: bool = False


class SettingsExport(BaseModel):
    scope: Scope = "user"


class SettingsImport(BaseModel):
    scope: Scope = "user"
    document: dict[str, Any]
    confirm: bool = False
    dry_run: bool = False


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=1024)
    token_name: str = "session"
    session_cookie: bool = False  # GUI: deliver the token only as an HttpOnly cookie


class SetupInitialize(BaseModel):
    admin_username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.\-]+$")
    admin_password: str = Field(min_length=12, max_length=1024)
    language: Literal["ja", "en"] = "ja"
    ui_mode: Literal["essential", "professional", "expert"] = "essential"
    purpose: str | None = Field(default=None, max_length=64)
    ai_enabled: bool = False
    external_ai_sending: Literal["disabled", "ask", "allowed"] = "ask"
    session_cookie: bool = False


class SettingsRollback(BaseModel):
    version: int
    confirm: bool = False
    dry_run: bool = False
