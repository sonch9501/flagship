from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

import httpx
import typer

from . import exit_codes as ec
from .client.api import ApiClient, CliError, local_error
from .config.profile import Profile, load_profile
from .output import Output
from .security import credentials


@dataclass
class State:
    out: Output
    profile: Profile
    timeout: float
    lang: str
    verbose: bool
    transport_client: httpx.Client | None = None  # test injection
    _client: ApiClient | None = field(default=None, repr=False)

    @property
    def interactive(self) -> bool:
        if os.environ.get("FLAGSHIP_NONINTERACTIVE") == "1" or self.out.json_mode:
            return False
        return sys.stdin.isatty() and sys.stdout.isatty()

    def client(self, *, require_auth: bool = True) -> ApiClient:
        if self._client is None:
            token = credentials.get_token(self.profile.name, self.profile.server)
            self._client = ApiClient(self.profile.server, token=token, device_id=self.profile.device_id,
                                     lang=self.lang, timeout=self.timeout, verbose=self.verbose,
                                     transport_client=self.transport_client)
        if require_auth and not self._client.authenticated:
            raise local_error(self.lang, "auth.required", ec.AUTH)
        return self._client


def state(ctx: typer.Context) -> State:
    return ctx.find_root().obj


def fail(st: State, e: CliError):
    st.out.error(e)
    raise typer.Exit(e.exit_code)


def require_confirmation(st: State, *, yes: bool, prompt: str) -> None:
    """Never approves implicitly in non-interactive mode."""
    if yes:
        return
    if not st.interactive:
        fail(st, CliError(ec.VALIDATION, "settings.confirmation_required",
                          "確認が必要な操作です" if st.lang == "ja" else "Confirmation required",
                          "非対話モードでは自動で承認しません。" if st.lang == "ja" else "Non-interactive mode never auto-approves.",
                          "内容を確認のうえ --yes を付けて再実行してください。" if st.lang == "ja" else "Re-run with --yes after review."))
    if not typer.confirm(prompt, default=False):
        st.out.info("中止しました。" if st.lang == "ja" else "Cancelled.")
        raise typer.Exit(ec.CANCELLED)
