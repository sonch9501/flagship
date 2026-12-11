"""flagship config — shared settings via the Settings API (same schema/validation as the GUI)."""
from __future__ import annotations

import json
from pathlib import Path

import typer

from .. import exit_codes as ec
from ..client.api import CliError
from ..context import fail, require_confirmation, state

app = typer.Typer(help="設定管理（GUIと共通の設定を操作）", no_args_is_help=True)

ScopeOpt = typer.Option("user", "--scope", "-s", help="system | user | device")
ModeOpt = typer.Option(None, "--mode", "-m", help="表示モード essential | professional | expert（既定: 設定値）")


def _coerce(raw: str, typ: dict):
    """Turn CLI text into JSON using the server-provided schema type. Validation itself stays server-side."""
    types = typ.get("type")
    types = types if isinstance(types, list) else [types]
    if raw.lower() == "null" and "null" in types:
        return None
    if "boolean" in types and raw.lower() in ("true", "false", "on", "off", "yes", "no", "1", "0"):
        return raw.lower() in ("true", "on", "yes", "1")
    if "integer" in types:
        try:
            return int(raw)
        except ValueError:
            pass
    if "number" in types:
        try:
            return float(raw)
        except ValueError:
            pass
    if "string" in types:
        return raw
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def _schema(c) -> dict:
    return {s["key"]: s for s in c.get("/settings/schema")["settings"]}


def _show_plan(st, plan: dict) -> None:
    if st.out.json_mode or st.out.quiet:
        return
    for d in plan["diff"]:
        if "lock" in d:
            st.out.out.print(f"  {d['key']}: lock {d['was_locked']} → {d['lock']}")
        else:
            before = d.get("effective_before", d["old"])
            st.out.out.print(f"  {d['key']}: {json.dumps(before, ensure_ascii=False)} → "
                             f"{'(unset)' if d['unset'] else json.dumps(d['new'], ensure_ascii=False)}")
    effects = {"restart": "反映には再起動が必要です", "reindex": "検索データの作り直しが必要です"}
    for i in plan.get("impacts", []):
        st.out.warn(effects.get(i, i))
    for k in plan.get("requires_confirmation", []):
        st.out.warn(f"{k}: 安全性や動作に大きく影響する変更です")


def _apply(st, body: dict, yes: bool, dry_run: bool):
    c = st.client()
    plan = c.post("/settings/validate", json_body=body)
    if not plan["valid"]:
        e0 = plan["errors"][0]
        raise CliError(ec.NOT_FOUND if e0["code"] == "settings.unknown_key" else
                       ec.AUTH if e0["code"] in ("auth.forbidden", "settings.locked_by_policy") else ec.VALIDATION,
                       e0["code"], "設定を変更できません" if st.lang == "ja" else "Cannot apply settings",
                       "; ".join(f"{e['key']}: {e['code']} {' '.join(e.get('messages', []))}".strip() for e in plan["errors"]),
                       detail=plan["errors"])
    _show_plan(st, plan)
    if dry_run:
        st.out.result({"dry_run": True, **plan})
        return
    if not plan["diff"]:
        st.out.result({"changed": False, "version": None}, lambda o: o.info("変更はありません。"))
        return
    if plan["requires_confirmation"]:
        require_confirmation(st, yes=yes, prompt="この変更を適用しますか？")
    res = c.patch("/settings", json_body={**body, "confirm": bool(plan["requires_confirmation"])})
    st.out.result({"changed": True, **res}, lambda o: o.success(f"設定を更新しました（version {res['version']}）"))


@app.command("get")
def get(ctx: typer.Context, key: str):
    """有効な設定値（適用範囲を解決した結果）を表示する。"""
    st = state(ctx)
    try:
        items = st.client().get("/settings", params={"mode": "expert", "q": key})["items"]
        item = next((i for i in items if i["key"] == key), None)
        if item is None:
            raise CliError(ec.NOT_FOUND, "settings.unknown_key", "設定項目が見つかりません", key)
    except CliError as e:
        fail(st, e)
    st.out.result(item, lambda o: o.out.print(
        f"{key} = {json.dumps(item['value'], ensure_ascii=False)}  [grey50](source: {item['source']}"
        f"{', locked by ' + item['locked_by'] if item['locked_by'] else ''})[/]" if not o.plain else
        f"{key}={json.dumps(item['value'], ensure_ascii=False)}"))


@app.command("list")
def list_(ctx: typer.Context, mode: str = ModeOpt, category: str = typer.Option(None, "--category", "-c"),
          search: str = typer.Option(None, "--search", "-q", help="設定項目の横断検索"),
          scope: str = typer.Option(None, "--scope", "-s", help="この範囲に直接設定されている値も表示")):
    """設定の一覧。Essentialモードでは上級者向け項目を表示しない。"""
    st = state(ctx)
    try:
        c = st.client()
        if mode is None:
            mode = c.get("/settings", params={"mode": "essential", "q": "general.ui_mode"})["items"][0]["value"]
        params = {"mode": mode}
        params.update({k: v for k, v in {"category": category, "q": search, "scope": scope}.items() if v})
        data = c.get("/settings", params=params)
    except CliError as e:
        fail(st, e)

    def render(o):
        t = o.table(f"FLAGSHIP Settings — {mode}")
        for col in ("Key", "設定", "値", "適用元"):
            t.add_column(col, overflow="fold")
        for i in data["items"]:
            src = i["source"] + (" 🔒" if i["locked_by"] and o.unicode_ok else " (locked)" if i["locked_by"] else "")
            t.add_row(i["key"], i["label"], json.dumps(i["value"], ensure_ascii=False), src)
        o.out.print(t)
        o.info(f"{len(data['items'])} 件 / version {data['version']}")
    st.out.result(data, render)


@app.command("set")
def set_(ctx: typer.Context, key: str, value: str, scope: str = ScopeOpt,
         lock: bool = typer.Option(None, "--lock/--unlock", help="管理者のみ: 下位の範囲での上書きを禁止"),
         yes: bool = typer.Option(False, "--yes", "-y", help="危険な変更の確認を省略"),
         dry_run: bool = typer.Option(False, "--dry-run", help="検証と差分表示のみ"),
         reason: str = typer.Option("", "--reason", help="変更理由（履歴に記録）")):
    """設定値を変更する。例: flagship config set appearance.theme dark"""
    st = state(ctx)
    try:
        schema = _schema(st.client())
        if key not in schema:
            raise CliError(ec.NOT_FOUND, "settings.unknown_key", "設定項目が見つかりません", key,
                           "flagship config list --mode expert -q <語句> で検索できます。")
        if schema[key].get("secret"):
            raise CliError(ec.USAGE, "request.invalid", "機密設定は引数で指定できません",
                           "シェル履歴やプロセス一覧に残るためです。", f"flagship config set-secret {key} を使用してください。")
        body = {"scope": scope, "set": {key: _coerce(value, schema[key]["type"])}, "reason": reason}
        if lock is not None:
            body["lock"] = {key: lock}
        _apply(st, body, yes, dry_run)
    except CliError as e:
        fail(st, e)


@app.command("set-secret")
def set_secret(ctx: typer.Context, key: str, scope: str = ScopeOpt,
               stdin: bool = typer.Option(False, "--stdin", help="値を標準入力から読む"),
               yes: bool = typer.Option(False, "--yes", "-y")):
    """機密設定を入力する（画面に表示せず、引数にも残さない）。"""
    import sys
    st = state(ctx)
    if stdin:
        value = sys.stdin.readline().rstrip("\r\n")
    elif st.interactive:
        value = typer.prompt(key, hide_input=True, confirmation_prompt=True)
    else:
        fail(st, CliError(ec.USAGE, "request.invalid", "非対話モードでは --stdin を使用してください"))
    try:
        _apply(st, {"scope": scope, "set": {key: value}}, yes, False)
    except CliError as e:
        fail(st, e)


@app.command("unset")
def unset(ctx: typer.Context, key: str, scope: str = ScopeOpt, yes: bool = typer.Option(False, "--yes", "-y")):
    """指定範囲の値を削除し、下位の範囲または初期値に戻す。"""
    st = state(ctx)
    try:
        _apply(st, {"scope": scope, "unset": [key]}, yes, False)
    except CliError as e:
        fail(st, e)


@app.command("reset")
def reset(ctx: typer.Context, keys: list[str] = typer.Argument(None), scope: str = ScopeOpt,
          yes: bool = typer.Option(False, "--yes", "-y")):
    """設定を初期値に戻す。キー省略時はその範囲の全設定（確認必須）。"""
    st = state(ctx)
    try:
        if not keys:
            require_confirmation(st, yes=yes, prompt=f"{scope} 範囲の設定をすべて初期値に戻しますか？")
        res = st.client().post("/settings/reset", json_body={"scope": scope, "keys": keys or None, "confirm": True})
    except CliError as e:
        fail(st, e)
    st.out.result(res, lambda o: o.success(f"{len(res['applied'])} 件を初期値に戻しました"))


@app.command("history")
def history(ctx: typer.Context, limit: int = typer.Option(20, "--limit", "-n")):
    """設定変更の履歴（誰が・いつ・どこから・何を）。"""
    st = state(ctx)
    try:
        data = st.client().get("/settings/history", params={"limit": limit})
    except CliError as e:
        fail(st, e)

    def render(o):
        t = o.table("Settings history")
        for col in ("ver", "日時", "操作者", "経路", "種別", "範囲", "変更"):
            t.add_column(col, overflow="fold")
        for h in data["items"]:
            t.add_row(str(h["version"]), h["at"][:19], h["actor"], h["client"], h["kind"], h["scope"],
                      ", ".join(c["key"] for c in h["changes"]))
        o.out.print(t)
    st.out.result(data, render)


@app.command("export")
def export(ctx: typer.Context, path: Path = typer.Argument(None, help="省略時は標準出力"), scope: str = ScopeOpt):
    """設定を書き出す（APIキーなどの機密情報は含まれない）。"""
    st = state(ctx)
    try:
        doc = st.client().post("/settings/export", json_body={"scope": scope})
    except CliError as e:
        fail(st, e)
    if path:
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        st.out.result({"exported": str(path), "count": len(doc["values"])},
                      lambda o: o.success(f"{len(doc['values'])} 件を書き出しました: {path}"))
    else:
        import sys
        sys.stdout.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


@app.command("import")
def import_(ctx: typer.Context, path: Path, scope: str = ScopeOpt, yes: bool = typer.Option(False, "--yes", "-y"),
            dry_run: bool = typer.Option(False, "--dry-run")):
    """書き出した設定ファイルを読み込む（適用前に差分を表示）。"""
    st = state(ctx)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        fail(st, CliError(ec.VALIDATION, "settings.import_invalid", "読み込めない設定ファイルです", str(path)))
    try:
        c = st.client()
        plan = c.post("/settings/import", json_body={"scope": scope, "document": doc, "dry_run": True})
        if not plan["valid"]:
            raise CliError(ec.VALIDATION, plan["errors"][0]["code"], "読み込めない設定が含まれています",
                           detail=plan["errors"])
        _show_plan(st, plan)
        if dry_run:
            st.out.result({"dry_run": True, **plan})
            return
        require_confirmation(st, yes=yes, prompt=f"{len(plan['diff'])} 件の変更を適用しますか？")
        res = c.post("/settings/import", json_body={"scope": scope, "document": doc, "confirm": True})
    except CliError as e:
        fail(st, e)
    st.out.result(res, lambda o: o.success(f"{len(res['applied'])} 件を読み込みました（version {res['version']}）"))


@app.command("schema")
def schema(ctx: typer.Context, key: str = typer.Argument(None)):
    """設定スキーマ（型・範囲・推奨値・説明）を表示する。"""
    st = state(ctx)
    try:
        data = st.client().get("/settings/schema")
    except CliError as e:
        fail(st, e)
    if key:
        data = next((s for s in data["settings"] if s["key"] == key), None)
        if data is None:
            fail(st, CliError(ec.NOT_FOUND, "settings.unknown_key", "設定項目が見つかりません", key))
    st.out.result(data)


@app.command("rollback")
def rollback(ctx: typer.Context, version: int = typer.Argument(..., help="取り消す変更の番号（flagship config history の ver）"),
             yes: bool = typer.Option(False, "--yes", "-y")):
    """指定した設定変更を取り消す（元に戻す変更を新しい履歴として記録）。"""
    st = state(ctx)
    try:
        c = st.client()
        plan = c.post("/settings/rollback", json_body={"version": version, "dry_run": True})
        _show_plan(st, plan)
        if not plan["diff"]:
            st.out.result({"changed": False}, lambda o: o.info("取り消す変更はありません。"))
            return
        require_confirmation(st, yes=yes, prompt=f"変更 #{version} を取り消しますか？")
        r = c.post("/settings/rollback", json_body={"version": version, "confirm": True})
    except CliError as e:
        fail(st, e)

    def render(o):
        o.success(f"変更 #{version} を取り消しました（version {r['version']}）")
        if r.get("skipped_secret_keys"):
            o.warn("機密設定は履歴から復元できないため対象外です: " + ", ".join(r["skipped_secret_keys"]))
    st.out.result(r, render)
