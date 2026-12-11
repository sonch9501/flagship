"""flagship backup / restore / export"""
from __future__ import annotations

from pathlib import Path

import typer

from .. import exit_codes as ec
from ..client.api import CliError
from ..context import fail, require_confirmation, state

backup_app = typer.Typer(help="バックアップ（作成・一覧・ダウンロード・削除）", no_args_is_help=True)
app = typer.Typer()


def _size(n: int) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:,.0f} {u}" if u == "B" else f"{n:,.1f} {u}"
        n /= 1024
    return str(n)


@backup_app.command("create")
def create(ctx: typer.Context, no_secrets: bool = typer.Option(False, "--no-secrets",
           help="APIキーの暗号鍵を含めない（復元後にAPIキーの再入力が必要）")):
    """今すぐバックアップを作成する（メモ・資料・設定・ユーザー・AIサービス接続）。"""
    st = state(ctx)
    try:
        with st.out.progress("バックアップ中…"):
            b = st.client().post("/backups", json_body={"include_secrets": not no_secrets})
    except CliError as e:
        fail(st, e)
    st.out.result(b, lambda o: o.success(f"{b['id']}（{_size(b['size'])}・メモ {b['counts'].get('notes', 0)} 件）"))


@backup_app.command("list")
def list_(ctx: typer.Context):
    """バックアップの一覧と自動バックアップの状態。"""
    st = state(ctx)
    try:
        data = st.client().get("/backups")
    except CliError as e:
        fail(st, e)

    def render(o):
        s = data["schedule"]
        o.out.print(f"自動バックアップ: {'オン（' + {'daily': '毎日', 'weekly': '毎週'}[s['frequency']] + f'・{s["retention_days"]}日保存）' if s['enabled'] else 'オフ'}"
                    + (f"  次回: {s['next_due'][:16].replace('T', ' ')} UTC" if s.get("next_due") else ""))
        o.out.print(f"保存先: {data['location']}\n")
        t = o.table()
        for col in ("ID", "作成", "種類", "サイズ", "メモ", "鍵"):
            t.add_column(col, overflow="fold")
        kinds = {"manual": "手動", "auto": "自動", "pre-restore": "復元前", "uploaded": "読込"}
        for b in data["items"]:
            if b.get("invalid"):
                t.add_row(b["id"], "—", "破損", _size(b["size"]), "—", "—")
                continue
            t.add_row(b["id"], b["created_at"][:16].replace("T", " "), kinds.get(b["kind"], b["kind"]), _size(b["size"]),
                      str(b["counts"].get("notes", 0)), "含む" if b["includes_secrets"] else "—")
        o.out.print(t)
    st.out.result(data, render)


@backup_app.command("download")
def download(ctx: typer.Context, backup_id: str, out: Path = typer.Option(None, "--out", "-o")):
    """バックアップを手元にダウンロードする。"""
    st = state(ctx)
    target = out or Path(backup_id)
    try:
        data = st.client().get(f"/backups/{backup_id}/download", binary=True)
    except CliError as e:
        fail(st, e)
    target.write_bytes(data)
    target.chmod(0o600)
    st.out.result({"saved": str(target), "bytes": len(data)}, lambda o: o.success(f"保存しました: {target}（{_size(len(data))}）"))


@backup_app.command("delete")
def delete(ctx: typer.Context, backup_id: str, yes: bool = typer.Option(False, "--yes", "-y")):
    """バックアップを削除する（元に戻せません）。"""
    st = state(ctx)
    require_confirmation(st, yes=yes, prompt=f"{backup_id} を削除しますか？")
    try:
        r = st.client().delete(f"/backups/{backup_id}", params={"confirm": True})
    except CliError as e:
        fail(st, e)
    st.out.result(r, lambda o: o.success("削除しました"))


@app.command("restore")
def restore(ctx: typer.Context, source: str = typer.Argument(..., help="バックアップID、または .zip ファイルのパス"),
            yes: bool = typer.Option(False, "--yes", "-y")):
    """バックアップから復元する。現在のデータは置き換えられます（直前に安全用バックアップを自動作成）。"""
    st = state(ctx)
    try:
        c = st.client()
        path = Path(source)
        if path.suffix == ".zip" and path.exists():
            with st.out.progress("アップロード中…"), path.open("rb") as fh:
                b = c.post("/backups/upload", files={"file": (path.name, fh, "application/zip")})
            backup_id = b["id"]
        else:
            backup_id = source
        info = c.post(f"/backups/{backup_id}/verify")["manifest"]
        if not st.out.json_mode:
            st.out.info(f"復元するバックアップ: {info['created_at'][:16].replace('T', ' ')} UTC・メモ {info['counts'].get('notes', 0)} 件・"
                        f"v{info.get('app_version')}")
        require_confirmation(st, yes=yes, prompt="現在のデータをこのバックアップで置き換えます。よろしいですか？")
        with st.out.progress("復元中…"):
            r = c.post(f"/backups/{backup_id}/restore", json_body={"confirm": True})
    except CliError as e:
        fail(st, e)

    def render(o):
        o.success(f"復元しました（安全用バックアップ: {r['safety_backup']}）")
        o.info("ユーザー情報も復元されたため、 flagship login で再ログインしてください。")
    st.out.result(r, render)


@app.command("export")
def export(ctx: typer.Context, out: Path = typer.Option(Path("flagship-knowledge.zip"), "--out", "-o"),
           include_trash: bool = typer.Option(False, "--include-trash")):
    """ナレッジを Markdown（カテゴリ別フォルダ・元ファイル付き）で書き出す。"""
    st = state(ctx)
    try:
        with st.out.progress("書き出し中…"):
            data = st.client().get("/export/knowledge", params={"include_trash": include_trash}, binary=True)
    except CliError as e:
        fail(st, e)
    out.write_bytes(data)
    st.out.result({"saved": str(out), "bytes": len(data)}, lambda o: o.success(f"書き出しました: {out}（{_size(len(data))}）"))
