from __future__ import annotations

import typer

from .. import exit_codes as ec
from ..client.api import CliError
from ..context import fail, state
from ..output import STATUS_STYLE

app = typer.Typer()

LABEL = {"ja": {"ok": "正常", "warning": "注意", "error": "異常", "unconfigured": "未設定"},
         "en": {"ok": "OK", "warning": "Warning", "error": "Error", "unconfigured": "Not configured"}}


@app.command("doctor")
def doctor(ctx: typer.Context,
           report: str = typer.Option(None, "--report", help="診断レポートを書き出すファイル（.json または .txt）")):
    """システム診断。異常があれば原因候補と修復手順を表示する（異常時の終了コード: 10）。"""
    st = state(ctx)
    try:
        c = st.client()
        with st.out.progress("診断中…"):
            r = c.post("/system/diagnostics")
            text = c.post("/system/diagnostics", params={"format": "text"}, raw=True) if report and report.endswith(".txt") else None
    except CliError as e:
        fail(st, e)
    if report:
        import json
        from pathlib import Path
        Path(report).write_text(text if text is not None else json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
        st.out.info(f"診断レポートを書き出しました: {report}")
    labels = LABEL.get(st.lang, LABEL["ja"])

    def render(o):
        from rich.text import Text
        o.out.print(f"FLAGSHIP Diagnostics  overall: {labels[r['overall']]}\n", style=None if o.plain else "bold")
        t = o.table()
        t.add_column("", no_wrap=True)
        t.add_column("check", no_wrap=True)
        t.add_column("summary", overflow="fold")
        for chk in r["checks"]:
            s = chk["status"]
            body = Text(chk["summary"])
            if chk.get("remediation"):
                body.append("\n→ " + chk["remediation"])
            if o.verbose and chk.get("detail"):
                body.append(f"\n{chk['detail']}", style="grey50")
            t.add_row(Text(f"{o.icon(s)} {labels[s]}", style=None if o.plain else STATUS_STYLE[s]), chk["id"], body)
        o.out.print(t)
    st.out.result(r, render)
    if r["overall"] == "error":
        raise typer.Exit(ec.DIAGNOSTIC_ERROR)
