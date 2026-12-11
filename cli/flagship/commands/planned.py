"""Commands reserved for later phases. They exist now so the command tree, help and exit codes are stable."""
from __future__ import annotations

import typer

from .. import exit_codes as ec
from ..client.api import CliError
from ..context import fail, state

PLANNED = {
    "ask": ("資料を使ったAIへの質問", 5),
    "agent": ("OpenCodeエージェント実行", 7), "update": ("更新確認・更新", 3),
}


def register(app: typer.Typer) -> None:
    for name, (desc, phase) in PLANNED.items():
        def _cmd(ctx: typer.Context, args: list[str] = typer.Argument(None, hidden=True), _name=name, _phase=phase):
            st = state(ctx)
            fail(st, CliError(ec.NOT_IMPLEMENTED, "feature.not_implemented",
                              f"flagship {_name} は準備中です" if st.lang == "ja" else f"flagship {_name} is coming soon",
                              f"Phase {_phase} で提供予定です。" if st.lang == "ja" else f"Planned for Phase {_phase}.",
                              "docs/MVP_PLAN.md を参照してください。"))
        app.command(name, help=f"{desc}（Phase {phase} で提供予定）", rich_help_panel="準備中 / Planned",
                    context_settings={"allow_extra_args": True, "ignore_unknown_options": True})(_cmd)
