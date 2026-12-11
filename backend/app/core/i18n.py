"""Localized strings loaded from shared/locales (single source for GUI, CLI and Core)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

SUPPORTED = ("ja", "en")
DEFAULT = "ja"


@lru_cache
def _load(shared_dir: str, lang: str) -> dict:
    return json.loads((Path(shared_dir) / "locales" / f"{lang}.json").read_text(encoding="utf-8"))


def pick_language(accept_language: str | None) -> str:
    if not accept_language:
        return DEFAULT
    for part in accept_language.split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in SUPPORTED:
            return code
    return DEFAULT


def catalog(shared_dir: Path, lang: str) -> dict:
    return _load(str(shared_dir), lang if lang in SUPPORTED else DEFAULT)
