import json

from app.core.config import REPO_ROOT
from app.configuration.registry import Registry


def test_registry_loads_and_locales_complete():
    reg = Registry(REPO_ROOT / "shared/schemas/settings.registry.json")
    cats = {c["id"] for c in reg.categories}
    for lang in ("ja", "en"):
        loc = json.loads((REPO_ROOT / f"shared/locales/{lang}.json").read_text())
        assert set(reg.settings) <= set(loc["settings"]), lang
        assert cats <= set(loc["categories"]), lang
    assert all(d.category in cats for d in reg.settings.values())


def test_error_codes_localized():
    ja = json.loads((REPO_ROOT / "shared/locales/ja.json").read_text())["errors"]
    en = json.loads((REPO_ROOT / "shared/locales/en.json").read_text())["errors"]
    assert set(ja) == set(en)
    for v in ja.values():
        assert v["title"] and v["cause"] and v["resolution"]
