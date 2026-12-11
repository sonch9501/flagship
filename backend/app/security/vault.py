"""FLAGSHIP Vault: encryption at rest for credentials (AI provider API keys).

A Fernet key is generated on first use at <data_dir>/vault.key with 0600 permissions. Decrypted values exist only
in memory while a request to the provider is made; they are never returned by the API, logged or exported.
"""
from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


class Vault:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "vault.key"
        self._f: Fernet | None = None

    def _fernet(self) -> Fernet:
        if self._f is None:
            if not self.path.exists():
                self.path.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(Fernet.generate_key())
            self._f = Fernet(self.path.read_bytes().strip())
        return self._f

    def encrypt(self, value: str) -> str:
        return self._fernet().encrypt(value.encode()).decode()

    def decrypt(self, token: str) -> str | None:
        try:
            return self._fernet().decrypt(token.encode()).decode()
        except (InvalidToken, ValueError):
            return None


def hint(secret: str) -> str:
    """Non-reversible display hint, e.g. 'sk-or-v1-…9f2c'."""
    s = secret.strip()
    if len(s) <= 8:
        return "…"
    prefix = s[:9] if s.startswith("sk-or-v1-") else s[:3]
    return f"{prefix}…{s[-4:]}"
