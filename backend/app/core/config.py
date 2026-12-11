"""Core runtime configuration (process-level). User-facing settings live in the settings registry."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class CoreConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FLAGSHIP_", env_file=".env", extra="ignore")

    data_dir: Path = REPO_ROOT / "data"
    database_url: str | None = None  # default: sqlite under data_dir (dev). Production: postgresql+psycopg://...
    shared_dir: Path = REPO_ROOT / "shared"
    web_dir: Path = REPO_ROOT / "frontend" / "dist"  # built GUI; served at / when present
    token_ttl_days: int = 30
    build: str = "dev"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"  # override only for testing / corporate gateways
    ollama_base_url: str = "http://127.0.0.1:11434"

    @property
    def effective_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'flagship.db').as_posix()}"


@lru_cache
def get_config() -> CoreConfig:
    return CoreConfig()
