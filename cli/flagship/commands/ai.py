"""flagship provider / model — AI service connections (OpenRouter)."""
from __future__ import annotations

import sys

import typer

from ..client.api import CliError
from ..context import fail, require_confirmation, state

provider_app = typer.Typer(help="AIサービスの接続（OpenRouter 対応）", no_args_is_help=True)
model_app = typer.Typer(help="利用可能なAIモデル", no_args_is_help=True)


def _read_key(st, stdin: bool) -> str:
    if stdin:
        return sys.stdin.readline().strip()
    if st.interactive:
        st.out.info("APIキーは https://openrouter.ai/settings/keys で発行できます。入力内容は表示されません。")
        return typer.prompt("APIキー", hide_input=True).strip()
    fail(st, CliError(2, "request.invalid", "非対話モードでは --stdin でAPIキーを渡してください",
                      "APIキーはシェル履歴やプロセス一覧に残るため、引数では受け付けません。"))


def _show_test(o, r: dict) -> None:
    k = r.get("key") or {}
    o.success(f"接続できました（{r['latency_ms']} ms・モデル {r['models_count']} 件）")
    if "embedding_models" in r:
        o.out.print(f"  埋め込み用モデル: {', '.join(r['embedding_models']) or 'なし（ flagship provider pull <ID> bge-m3 で取得）'}")
    if k:
        rem = k.get("limit_remaining")
        lim = k.get("limit")
        o.out.print(f"  残り利用枠: {'無制限' if lim is None else f'${rem:,.2f} / ${lim:,.2f}'}   利用額: ${k.get('usage') or 0:,.2f}"
                    + ("   (無料枠)" if k.get("is_free_tier") else ""))


@provider_app.command("add")
def add(ctx: typer.Context, kind: str = typer.Argument("openrouter", help="openrouter | ollama | openai_compatible"),
        base_url: str = typer.Option(None, "--base-url", help="openai_compatible のときの接続先"),
        model: str = typer.Option(None, "--model", "-m", help="既定のモデルID（例: anthropic/claude-sonnet-4.5）"),
        name: str = typer.Option(None, "--name"), stdin: bool = typer.Option(False, "--stdin", help="APIキーを標準入力から読む")):
    """AIサービスを追加する。保存前に接続テストを行い、失敗した場合は保存しません。"""
    st = state(ctx)
    key = None if kind == "ollama" else _read_key(st, stdin)
    try:
        with st.out.progress("接続テスト中…"):
            r = st.client().post("/providers", json_body={"kind": kind, "api_key": key, "base_url": base_url,
                                                          "default_model": model, "name": name})
    except CliError as e:
        fail(st, e)
    finally:
        key = ""

    def render(o):
        _show_test(o, r["test"])
        o.success(f"{r['name']} を追加しました（#{r['id']}・キー {r['api_key_hint']}）")
        if not r["default_model"]:
            o.info(f"既定モデルは  flagship model list -p {r['id']}  で選び、 flagship provider set-model {r['id']} <ID>  で設定できます。")
    st.out.result(r, render)


@provider_app.command("list")
def list_(ctx: typer.Context):
    """登録済みのAIサービス。"""
    st = state(ctx)
    try:
        data = st.client().get("/providers")
    except CliError as e:
        fail(st, e)

    def render(o):
        if not data["items"]:
            o.info("AIサービスは未登録です。 flagship provider add openrouter で追加できます。")
            return
        t = o.table()
        for col in ("ID", "名前", "キー", "既定モデル", "状態"):
            t.add_column(col, overflow="fold")
        for p in data["items"]:
            status = "無効" if not p["enabled"] else {True: "正常", False: "異常", None: "未確認"}[p["last_test_ok"]]
            t.add_row(str(p["id"]), p["name"], p["api_key_hint"], p["default_model"] or "—", status)
        o.out.print(t)
    st.out.result(data, render)


@provider_app.command("test")
def test(ctx: typer.Context, provider_id: int):
    """接続テスト（キーの有効性・残り利用枠・モデル数）。"""
    st = state(ctx)
    try:
        with st.out.progress("接続テスト中…"):
            r = st.client().post(f"/providers/{provider_id}/test")
    except CliError as e:
        fail(st, e)
    st.out.result(r, lambda o: _show_test(o, r))


@provider_app.command("set-model")
def set_model(ctx: typer.Context, provider_id: int, model_id: str):
    """既定のモデルを設定する。"""
    st = state(ctx)
    try:
        r = st.client().patch(f"/providers/{provider_id}", json_body={"default_model": model_id})
    except CliError as e:
        fail(st, e)
    st.out.result(r, lambda o: o.success(f"既定モデルを {model_id} にしました"))


@provider_app.command("set-key")
def set_key(ctx: typer.Context, provider_id: int, stdin: bool = typer.Option(False, "--stdin")):
    """APIキーを入れ替える（接続テストに成功した場合のみ保存）。"""
    st = state(ctx)
    key = _read_key(st, stdin)
    try:
        r = st.client().patch(f"/providers/{provider_id}", json_body={"api_key": key})
    except CliError as e:
        fail(st, e)
    st.out.result(r, lambda o: o.success(f"APIキーを更新しました（{r['api_key_hint']}）"))


@provider_app.command("remove")
def remove(ctx: typer.Context, provider_id: int, yes: bool = typer.Option(False, "--yes", "-y")):
    """AIサービスの登録を削除する（保存したAPIキーも削除されます）。"""
    st = state(ctx)
    require_confirmation(st, yes=yes, prompt=f"AIサービス #{provider_id} を削除しますか？")
    try:
        r = st.client().delete(f"/providers/{provider_id}", params={"confirm": True})
    except CliError as e:
        fail(st, e)
    st.out.result(r, lambda o: o.success("削除しました"))


@model_app.command("list")
def model_list(ctx: typer.Context, provider_id: int = typer.Option(None, "--provider", "-p"),
               query: str = typer.Option(None, "--search", "-q"), free: bool = typer.Option(False, "--free", help="無料モデルのみ"),
               limit: int = typer.Option(30, "--limit", "-n")):
    """AIサービスで使えるモデルの一覧（料金は 100万トークンあたりの USD）。"""
    st = state(ctx)
    try:
        c = st.client()
        if provider_id is None:
            items = c.get("/providers")["items"]
            if not items:
                fail(st, CliError(6, "not_found", "AIサービスが登録されていません", "", "flagship provider add openrouter で追加してください。"))
            provider_id = items[0]["id"]
        params = {"free_only": free}
        if query:
            params["q"] = query
        with st.out.progress("モデル一覧を取得中…"):
            data = c.get(f"/providers/{provider_id}/models", params=params)
    except CliError as e:
        fail(st, e)

    def render(o):
        t = o.table()
        for col in ("", "モデルID", "コンテキスト", "入力 $/M", "出力 $/M"):
            t.add_column(col, overflow="fold")
        for m in data["items"][:limit]:
            mark = "★" if m.get("recommended") else ("●" if m["id"] == data["default_model"] else "")
            price = lambda v: "無料" if m["free"] else ("—" if v is None else f"{v:,.2f}")  # noqa: E731
            t.add_row(mark, m["id"], f"{m['context_length']:,}" if m["context_length"] else "—",
                      price(m["prompt_per_mtok"]), price(m["completion_per_mtok"]))
        o.out.print(t)
        o.info(f"{min(limit, data['total'])} / {data['total']} 件　★ 推奨  ● 既定")
    st.out.result(data, render)


@provider_app.command("pull")
def pull(ctx: typer.Context, provider_id: int, model: str = typer.Argument(..., help="例: bge-m3"),
         yes: bool = typer.Option(False, "--yes", "-y")):
    """Ollama にモデルをダウンロードさせる（数百MB〜数GB）。"""
    import time
    st = state(ctx)
    require_confirmation(st, yes=yes, prompt=f"Ollama に {model} をダウンロードしますか？")
    try:
        c = st.client()
        c.post(f"/providers/{provider_id}/pull", json_body={"model": model})
        while True:
            j = c.get(f"/providers/{provider_id}/pull")
            if j["state"] != "running":
                break
            if not st.out.json_mode and j.get("total"):
                st.out.err.print(f"\r{j['status']}  {j['completed'] * 100 // max(j['total'], 1)}%", end="")
            time.sleep(1)
    except CliError as e:
        fail(st, e)
    if j["state"] == "failed":
        fail(st, CliError(5, j.get("error") or "provider.bad_response", "モデルを取得できませんでした", model))
    st.out.result(j, lambda o: o.success(f"{model} を取得しました"))
