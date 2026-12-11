"""FLAGSHIP Terminal entrypoint.

`flagship`            → interactive TUI (when stdin/stdout are a TTY)
`flagship <command>`  → standard CLI
FLAGSHIP_NONINTERACTIVE=1 or --json → automation mode (no prompts, no implicit approval)
"""
from __future__ import annotations

import os
import sys

import typer

from . import __version__
from . import exit_codes as ec
from .commands import config as config_cmd
from .commands import doctor as doctor_cmd
from .commands import ai as ai_cmd
from .commands import backup as backup_cmd
from .commands import knowledge as knowledge_cmd
from .commands import planned
from .commands import session
from .config.profile import load_profile
from .context import State
from .output import Output

app = typer.Typer(name="flagship", help="FLAGSHIP — Engineering Knowledge, Reimagined.",
                  add_completion=True, rich_markup_mode="rich", invoke_without_command=True,
                  context_settings={"help_option_names": ["--help", "-h"]})


def _lang() -> str:
    v = (os.environ.get("FLAGSHIP_LANG") or os.environ.get("LC_ALL") or os.environ.get("LANG") or "ja").lower()
    return "en" if v.startswith("en") else "ja"


def _version_cb(value: bool):
    if value:
        sys.stdout.write(f"flagship-cli {__version__}\n")
        raise typer.Exit(ec.OK)


@app.callback()
def main(ctx: typer.Context,
         json_out: bool = typer.Option(False, "--json", help="機械処理用JSONのみを標準出力へ出力"),
         plain: bool = typer.Option(False, "--plain", help="装飾なしのテキスト出力"),
         quiet: bool = typer.Option(False, "--quiet", "-q", help="結果以外の表示を抑制"),
         verbose: bool = typer.Option(False, "--verbose", "-v", help="技術的な詳細を表示"),
         no_color: bool = typer.Option(False, "--no-color", help="色を使わない（NO_COLOR も尊重）"),
         profile: str = typer.Option(None, "--profile", help="接続プロファイル名"),
         server: str = typer.Option(None, "--server", help="FLAGSHIP Core のURL"),
         timeout: float = typer.Option(30.0, "--timeout", help="通信タイムアウト（秒）"),
         version: bool = typer.Option(False, "--version", callback=_version_cb, is_eager=True, help="バージョン表示")):
    no_color = no_color or bool(os.environ.get("NO_COLOR"))
    if ctx.obj is None or not isinstance(ctx.obj, State):
        transport = ctx.obj.get("transport_client") if isinstance(ctx.obj, dict) else None
        ctx.obj = State(out=Output(json_mode=json_out, plain=plain, quiet=quiet, verbose=verbose, no_color=no_color),
                        profile=load_profile(profile, server), timeout=timeout, lang=_lang(), verbose=verbose,
                        transport_client=transport)
    if ctx.invoked_subcommand is None:
        st: State = ctx.obj
        if st.interactive:
            from .tui.app import run_tui
            run_tui(st)
            raise typer.Exit(ec.OK)
        sys.stdout.write(ctx.get_help() + "\n")
        raise typer.Exit(ec.USAGE)


app.add_typer(session.app)
app.add_typer(doctor_cmd.app)
app.add_typer(config_cmd.app, name="config")
app.add_typer(knowledge_cmd.note_app, name="note")
app.add_typer(knowledge_cmd.app)
app.add_typer(knowledge_cmd.index_app, name="index")
app.add_typer(ai_cmd.provider_app, name="provider")
app.add_typer(ai_cmd.model_app, name="model")
app.add_typer(backup_cmd.backup_app, name="backup")
app.add_typer(backup_cmd.app)
planned.register(app)


def run() -> None:
    try:
        app()
    except KeyboardInterrupt:
        sys.stderr.write("\n中止しました（Ctrl+C）\n")
        sys.exit(ec.CANCELLED)


if __name__ == "__main__":
    run()
