"""Loads shared/schemas/settings.registry.json — the single source of truth for every setting.

Validation is implemented once, here. GUI and CLI call /settings/validate instead of re-implementing rules.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from jsonschema import Draft202012Validator

SCOPES = ("system", "user", "device")  # low -> high precedence
MODES = ("essential", "professional", "expert")


@dataclass(frozen=True)
class SettingDef:
    key: str
    category: str
    type: dict
    default: object
    mode: str
    scopes: tuple[str, ...]
    recommended: object = None
    effects: tuple[str, ...] = ()
    secret: bool = False
    danger_values: tuple = ()
    admin_only: bool = False
    validator: Draft202012Validator = field(repr=False, compare=False, default=None)

    def errors(self, value) -> list[str]:
        return [e.message for e in self.validator.iter_errors(value)]

    def is_dangerous(self, value) -> bool:
        return any(value == v and type(value) is type(v) for v in self.danger_values)

    def visible_in(self, mode: str) -> bool:
        return MODES.index(self.mode) <= MODES.index(mode)

    def public(self) -> dict:
        d = {"key": self.key, "category": self.category, "type": self.type, "default": None if self.secret else self.default,
             "mode": self.mode, "scopes": list(self.scopes), "recommended": self.recommended,
             "effects": list(self.effects), "secret": self.secret, "admin_only": self.admin_only,
             "requires_confirmation_for": list(self.danger_values)}
        return d


class Registry:
    def __init__(self, path: Path):
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.raw = raw
        self.schema_version: int = raw["schema_version"]
        self.categories = raw["categories"]
        self.settings: dict[str, SettingDef] = {}
        for s in raw["settings"]:
            Draft202012Validator.check_schema(s["type"])
            d = SettingDef(
                key=s["key"], category=s["category"], type=s["type"], default=s["default"], mode=s["mode"],
                scopes=tuple(s["scopes"]), recommended=s.get("recommended"), effects=tuple(s.get("effects", [])),
                secret=bool(s.get("secret")), danger_values=tuple((s.get("danger") or {}).get("when_value_in", [])),
                admin_only=bool(s.get("admin_only")), validator=Draft202012Validator(s["type"]),
            )
            if d.errors(d.default):
                raise ValueError(f"default of {d.key} violates its own schema")
            if d.mode not in MODES or any(sc not in SCOPES for sc in d.scopes):
                raise ValueError(f"bad mode/scope in {d.key}")
            self.settings[d.key] = d

    def get(self, key: str) -> SettingDef | None:
        return self.settings.get(key)
