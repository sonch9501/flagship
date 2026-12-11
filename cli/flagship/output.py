"""Output separation.

--json   : stdout carries exactly one JSON document; nothing else (no colors, spinners, progress).
           Errors go to stderr as JSON.
--plain  : no colors/boxes; stable, grep-friendly text.
default  : Rich formatting on stdout; diagnostics/progress on stderr.
"""
from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from typing import Any

from rich.console import Console
from rich.table import Table

from .client.api import CliError

STATUS_STYLE = {"ok": "green", "warning": "yellow", "error": "red", "unconfigured": "grey50"}
STATUS_ICON = {"ok": "●", "warning": "▲", "error": "✕", "unconfigured": "○"}
STATUS_ASCII = {"ok": "[OK]", "warning": "[!!]", "error": "[XX]", "unconfigured": "[--]"}


class Output:
    def __init__(self, *, json_mode: bool, plain: bool, quiet: bool, verbose: bool, no_color: bool):
        self.json_mode, self.plain, self.quiet, self.verbose = json_mode, plain, quiet, verbose
        color = not (no_color or plain or json_mode)
        self.out = Console(file=sys.stdout, no_color=not color, highlight=False,
                           force_terminal=None if color else False, soft_wrap=plain or json_mode)
        self.err = Console(file=sys.stderr, no_color=not color, highlight=False,
                           force_terminal=None if color else False)

    @property
    def unicode_ok(self) -> bool:
        enc = (getattr(sys.stdout, "encoding", "") or "").lower()
        return "utf" in enc and not self.plain

    def icon(self, status: str) -> str:
        return STATUS_ICON[status] if self.unicode_ok else STATUS_ASCII[status]

    # ----- primary result -----
    def result(self, data: Any, render=None) -> None:
        if self.json_mode:
            sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")
            sys.stdout.flush()
        elif render is not None:
            render(self)
        elif not self.quiet:
            self.out.print_json(data=data) if not self.plain else sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")

    # ----- human messages (never on stdout in json mode) -----
    def info(self, msg: str) -> None:
        if not self.quiet and not self.json_mode:
            self.err.print(msg)

    def success(self, msg: str) -> None:
        if not self.quiet and not self.json_mode:
            self.out.print(f"[green]✓[/] {msg}" if self.unicode_ok else f"OK: {msg}")

    def warn(self, msg: str) -> None:
        if not self.json_mode:
            self.err.print(f"[yellow]![/] {msg}")

    def debug(self, msg: str) -> None:
        if self.verbose and not self.json_mode:
            self.err.print(f"[grey50]{msg}[/]")

    def error(self, e: CliError) -> None:
        if self.json_mode:
            sys.stderr.write(json.dumps({"error": e.to_dict()}, ensure_ascii=False) + "\n")
            return
        self.err.print(f"[bold red]{e.title}[/]")
        if e.cause:
            self.err.print(f"  {e.cause}")
        if e.resolution:
            self.err.print(f"  → {e.resolution}")
        if self.verbose:
            self.err.print(f"[grey50]  code={e.code} status={e.status} exit={e.exit_code}[/]")
            if e.detail is not None:
                self.err.print_json(data=e.detail)

    @contextmanager
    def progress(self, msg: str):
        if self.json_mode or self.quiet or self.plain or not self.err.is_terminal:
            yield
            return
        with self.err.status(msg, spinner="dots"):
            yield

    def table(self, title: str | None = None) -> Table:
        return Table(title=title, box=None if self.plain else __import__("rich.box").box.SIMPLE_HEAD,
                     header_style="bold", show_edge=False, pad_edge=False)
