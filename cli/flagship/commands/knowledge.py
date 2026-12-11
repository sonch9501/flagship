"""flagship note / search / import — the same knowledge the GUI shows (via FLAGSHIP Core API)."""
from __future__ import annotations

import sys
from pathlib import Path

import typer
from rich.text import Text

from .. import exit_codes as ec
from ..client.api import CliError
from ..context import fail, require_confirmation, state

note_app = typer.Typer(help="メモの登録・一覧・編集", no_args_is_help=True)
app = typer.Typer()


def _hl(s: str, plain: bool) -> Text | str:
    """Render \\x02…\\x03 highlight markers from the search API."""
    if plain:
        return s.replace("\x02", "[").replace("\x03", "]")
    t = Text()
    on = False
    for part in s.replace("\x03", "\x02").split("\x02"):
        if part:
            t.append(part, style="bold reverse" if on else None)
        on = not on
    return t


def _when(iso: str | None) -> str:
    return (iso or "")[:16].replace("T", " ")


@note_app.command("add")
def note_add(ctx: typer.Context, title: str = typer.Argument(..., help="タイトル"),
             body: str = typer.Option(None, "--body", "-b", help="本文（省略時は標準入力。対話時はエディターを開く）"),
             category: str = typer.Option(None, "--category", "-c"), tag: list[str] = typer.Option(None, "--tag", "-t")):
    """メモを登録する。例: echo "本文" | flagship note add "タイトル" -c インフラ"""
    st = state(ctx)
    if body is None:
        if not sys.stdin.isatty():
            body = sys.stdin.read()
        elif st.interactive:
            body = typer.edit("") or ""
        else:
            body = ""
    try:
        n = st.client().post("/notes", json_body={"title": title, "body": body, "category": category, "tags": tag or []})
    except CliError as e:
        fail(st, e)
    st.out.result(n, lambda o: o.success(f"メモ #{n['id']} を登録しました（{n['category']}）"))


@note_app.command("list")
def note_list(ctx: typer.Context, category: str = typer.Option(None, "--category", "-c"),
              limit: int = typer.Option(30, "--limit", "-n"), trash: bool = typer.Option(False, "--trash", help="ゴミ箱を表示")):
    """メモと取り込んだ資料の一覧（更新が新しい順）。"""
    st = state(ctx)
    try:
        data = st.client().get("/notes", params={"category": category, "limit": limit, "trash": trash} if category
                               else {"limit": limit, "trash": trash})
    except CliError as e:
        fail(st, e)

    def render(o):
        t = o.table()
        for col in ("ID", "タイトル", "カテゴリ", "種別", "更新"):
            t.add_column(col, overflow="fold")
        for n in data["items"]:
            t.add_row(str(n["id"]), n["title"] or "(無題)", n["category"], "資料" if n["kind"] == "document" else "メモ",
                      _when(n["updated_at"]))
        o.out.print(t)
        o.info(f"{len(data['items'])} / {data['total']} 件")
    st.out.result(data, render)


@note_app.command("show")
def note_show(ctx: typer.Context, note_id: int):
    """メモの内容を表示する（Markdown 表示）。"""
    st = state(ctx)
    try:
        n = st.client().get(f"/notes/{note_id}")
    except CliError as e:
        fail(st, e)

    def render(o):
        from rich.markdown import Markdown
        o.out.print(f"[bold]{n['title'] or '(無題)'}[/]" if not o.plain else (n["title"] or "(無題)"))
        meta = f"#{n['id']}  {n['category']}  {_when(n['updated_at'])}" + (f"  {' '.join('#' + t for t in n['tags'])}" if n["tags"] else "")
        o.out.print(meta, style=None if o.plain else "grey50")
        o.out.print()
        o.out.print(n["body"] if o.plain else Markdown(n["body"]))
    st.out.result(n, render)


@note_app.command("edit")
def note_edit(ctx: typer.Context, note_id: int, title: str = typer.Option(None, "--title"),
              category: str = typer.Option(None, "--category", "-c"), tag: list[str] = typer.Option(None, "--tag", "-t"),
              stdin: bool = typer.Option(False, "--stdin", help="本文を標準入力で置き換える")):
    """メモを編集する。オプションなしの対話時はエディターで本文を開く。"""
    st = state(ctx)
    try:
        c = st.client()
        n = c.get(f"/notes/{note_id}")
        patch: dict = {"base_updated_at": n["updated_at"]}
        if title is not None:
            patch["title"] = title
        if category is not None:
            patch["category"] = category
        if tag:
            patch["tags"] = tag
        if stdin:
            patch["body"] = sys.stdin.read()
        elif len(patch) == 1 and st.interactive:
            edited = typer.edit(n["body"])
            if edited is None:
                st.out.info("変更はありません。")
                return
            patch["body"] = edited
        r = c.patch(f"/notes/{note_id}", json_body=patch)
    except CliError as e:
        fail(st, e)
    st.out.result(r, lambda o: o.success(f"メモ #{note_id} を更新しました"))


@note_app.command("delete")
def note_delete(ctx: typer.Context, note_id: int, permanent: bool = typer.Option(False, "--permanent", help="ゴミ箱から完全に削除"),
                yes: bool = typer.Option(False, "--yes", "-y")):
    """メモをゴミ箱へ移動する（--permanent で完全削除。元に戻せません）。"""
    st = state(ctx)
    if permanent:
        require_confirmation(st, yes=yes, prompt=f"メモ #{note_id} を完全に削除します。元に戻せません。よろしいですか？")
    try:
        r = st.client().delete(f"/notes/{note_id}", params={"permanent": permanent, "confirm": permanent})
    except CliError as e:
        fail(st, e)
    st.out.result(r, lambda o: o.success("完全に削除しました" if permanent else f"メモ #{note_id} をゴミ箱へ移動しました（flagship note restore {note_id} で戻せます）"))


@note_app.command("restore")
def note_restore(ctx: typer.Context, note_id: int):
    """ゴミ箱のメモを元に戻す。"""
    st = state(ctx)
    try:
        r = st.client().post(f"/notes/{note_id}/restore")
    except CliError as e:
        fail(st, e)
    st.out.result(r, lambda o: o.success(f"メモ #{note_id} を元に戻しました"))


@app.command("search")
def search(ctx: typer.Context, query: list[str] = typer.Argument(..., help="検索語（空白区切りで AND）"),
           category: str = typer.Option(None, "--category", "-c"), limit: int = typer.Option(20, "--limit", "-n"),
           mode: str = typer.Option("auto", "--mode", "-m", help="auto | hybrid | keyword | semantic")):
    """ナレッジ検索（全文検索＋意味で検索）。例: flagship search "AWS IAM エラー\""""
    st = state(ctx)
    q = " ".join(query)
    try:
        params = {"q": q, "limit": limit, "mode": mode}
        if category:
            params["category"] = category
        data = st.client().get("/search", params=params)
    except CliError as e:
        fail(st, e)
    if st.out.json_mode:  # machine output: strip markers
        for it in data["items"]:
            it["snippet"] = it["snippet"].replace("\x02", "").replace("\x03", "")
            it["title_highlight"] = it["title_highlight"].replace("\x02", "").replace("\x03", "")

    def render(o):
        if not data["items"]:
            o.info(f"「{q}」に一致する項目はありません。")
            return
        for it in data["items"]:
            head = Text(f"#{it['id']}  ") if not o.plain else f"#{it['id']}  "
            if o.plain:
                o.out.print(f"{head}{_hl(it['title_highlight'] or '(無題)', True)}  [{it['category']}]")
                o.out.print(f"    {_hl(it['snippet'], True)}")
            else:
                head.append_text(_hl(it["title_highlight"] or "(無題)", False))
                head.append(f"  {it['category']}", style="grey50")
                if it.get("match") == "semantic":
                    head.append("  意味が近い", style="cyan")
                o.out.print(head)
                o.out.print(Text("    ").append_text(_hl(it["snippet"], False)), style="grey70")
        o.info(f"{data['total']} 件（{ {'hybrid': '全文＋意味', 'keyword': '全文', 'semantic': '意味'}.get(data.get('mode'), '') }）")
    st.out.result(data, render)


@app.command("import")
def import_files(ctx: typer.Context, paths: list[Path] = typer.Argument(..., exists=True, dir_okay=False, readable=True),
                 category: str = typer.Option(None, "--category", "-c")):
    """資料を取り込む（.md .txt .pdf .docx .html など）。本文は検索対象になり、元ファイルも保存されます。"""
    st = state(ctx)
    results, failed = [], []
    c = None
    try:
        c = st.client()
    except CliError as e:
        fail(st, e)
    for path in paths:
        try:
            with st.out.progress(f"{path.name} を取り込み中…"):
                with path.open("rb") as fh:
                    r = c.post("/documents/import", files={"file": (path.name, fh, "application/octet-stream")},
                               data={"category": category} if category else None)
            results.append({"file": str(path), "id": r["id"], "title": r["title"], "chars": r["chars"]})
            st.out.success(f"{path.name} → #{r['id']}（{r['chars']:,} 文字）")
        except CliError as e:
            failed.append({"file": str(path), "error": e.to_dict()})
            st.out.error(e)
    st.out.result({"imported": results, "failed": failed}, lambda o: None)
    if failed:
        raise typer.Exit(ec.VALIDATION)


index_app = typer.Typer(help="意味で検索するための検索データ（ベクトル索引）", no_args_is_help=True)


@index_app.command("status")
def index_status(ctx: typer.Context):
    """検索データの作成状況。"""
    st = state(ctx)
    try:
        s = st.client().get("/index/status")
    except CliError as e:
        fail(st, e)

    def render(o):
        if not s["enabled"]:
            o.out.print("意味で検索: オフ（ flagship config set search.semantic true --scope system でオン）")
            return
        where = {"local": "このMac", "ollama": "Ollama", "openrouter": "OpenRouter"}[s["provider"]]
        o.out.print(f"意味で検索: オン  場所: {where}  モデル: {s['model']}  次元: {s['dims'] or '—'}")
        o.out.print(f"進み具合: {s['indexed']}/{s['total']} 件（{s['chunks']} 区切り）" + ("  作成中…" if s["running"] else ""))
        if s["last_error"]:
            o.warn(f"エラー: {s['last_error']}  → flagship doctor で詳細を確認できます")
    st.out.result(s, render)


@index_app.command("rebuild")
def index_rebuild(ctx: typer.Context, yes: bool = typer.Option(False, "--yes", "-y")):
    """検索データを最初から作り直す。"""
    st = state(ctx)
    require_confirmation(st, yes=yes, prompt="検索データを作り直しますか？（作成中は意味での検索が一時的に弱くなります）")
    try:
        r = st.client().post("/index/rebuild", json_body={"confirm": True})
    except CliError as e:
        fail(st, e)
    st.out.result(r, lambda o: o.success("作り直しを開始しました（ flagship index status で確認）"))
