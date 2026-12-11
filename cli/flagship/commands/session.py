"""setup / login / logout / status / version"""
from __future__ import annotations

import sys

import typer

from .. import __version__
from .. import exit_codes as ec
from ..client.api import CliError
from ..config.profile import save_profile
from ..context import fail, require_confirmation, state
from ..security import credentials

app = typer.Typer()


def _read_secret_stdin() -> str:
    data = sys.stdin.readline().rstrip("\r\n")
    if not data:
        raise typer.BadParameter("stdin is empty")
    return data


@app.command("login")
def login(ctx: typer.Context,
          username: str = typer.Option(None, "--username", "-u", help="ユーザー名"),
          password_stdin: bool = typer.Option(False, "--password-stdin",
                                              help="パスワードを標準入力から読む（自動化用。引数では受け付けません）")):
    """FLAGSHIP Core にログインし、トークンをOSのキーチェーンに保存する。"""
    st = state(ctx)
    try:
        c = st.client(require_auth=False)
        if not username:
            if not st.interactive:
                fail(st, CliError(ec.USAGE, "request.invalid", "--username が必要です"))
            username = typer.prompt("ユーザー名" if st.lang == "ja" else "Username")
        if password_stdin:
            password = _read_secret_stdin()
        elif st.interactive:
            password = typer.prompt("パスワード" if st.lang == "ja" else "Password", hide_input=True)
        else:
            fail(st, CliError(ec.USAGE, "request.invalid", "非対話モードでは --password-stdin を使用してください"))
        with st.out.progress("ログイン中…"):
            r = c.post("/auth/login", json_body={"username": username, "password": password, "token_name": "cli"})
        backend = credentials.set_token(st.profile.name, st.profile.server, r["token"])
        save_profile(st.profile.name, server=st.profile.server)
        if backend == "file":
            st.out.warn("OSのキーチェーンが利用できないため、権限600のファイルに保存しました。" if st.lang == "ja"
                        else "OS keychain unavailable; token stored in a 0600 file.")
        st.out.result({"logged_in": True, "user": r["user"], "server": st.profile.server, "expires_at": r["expires_at"],
                       "credential_store": backend},
                      lambda o: o.success(f"{r['user']['username']} としてログインしました（{st.profile.server}）"
                                          if st.lang == "ja" else f"Logged in as {r['user']['username']}"))
    except CliError as e:
        fail(st, e)


@app.command("logout")
def logout(ctx: typer.Context):
    """ログアウトし、保存済みのトークンを削除する。"""
    st = state(ctx)
    try:
        c = st.client(require_auth=False)
        if c.authenticated:
            try:
                c.post("/auth/logout")
            except CliError as e:
                if e.exit_code != ec.AUTH:
                    raise
    except CliError as e:
        if e.exit_code != ec.CONNECTION:
            fail(st, e)
        st.out.warn("サーバーに接続できなかったため、この端末のトークンのみ削除しました。")
    credentials.delete_token(st.profile.name, st.profile.server)
    st.out.result({"logged_out": True}, lambda o: o.success("ログアウトしました" if st.lang == "ja" else "Logged out"))


@app.command("status")
def status(ctx: typer.Context):
    """システム稼働状況を表示する。"""
    st = state(ctx)
    try:
        c = st.client(require_auth=False)
        with st.out.progress("確認中…"):
            health = c.get("/system/health")
            setup = c.get("/setup/status")
            me = c.get("/auth/me") if c.authenticated else None
    except CliError as e:
        fail(st, e)
    data = {"server": st.profile.server, "profile": st.profile.name, "core": health, "initialized": setup["initialized"],
            "user": me}

    def render(o):
        ok = health["status"] == "ok"
        o.out.print(f"[bold]FLAGSHIP[/]  {o.icon('ok' if ok else 'error')} Core {'connected' if ok else 'unhealthy'}"
                    f"  v{health['version']}")
        o.out.print(f"  Server   {st.profile.server}  (profile: {st.profile.name})")
        o.out.print(f"  Setup    {'完了' if setup['initialized'] else '未実施 → flagship setup'}")
        o.out.print(f"  User     {me['username'] + ' (' + me['role'] + ')' if me else '未ログイン → flagship login'}")
    st.out.result(data, render)


@app.command("version")
def version(ctx: typer.Context):
    """CLIとサーバーのバージョンを表示する。"""
    st = state(ctx)
    server = None
    try:
        server = st.client(require_auth=False).get("/system/health").get("version")
    except CliError:
        pass
    st.out.result({"cli": __version__, "server": server},
                  lambda o: o.out.print(f"flagship-cli {__version__}" + (f"  (core {server})" if server else "")))


@app.command("setup")
def setup(ctx: typer.Context,
          server: str = typer.Option(None, "--server-url", help="接続先サーバー（例: http://127.0.0.1:8000）"),
          admin_username: str = typer.Option(None, "--admin-username"),
          password_stdin: bool = typer.Option(False, "--password-stdin", help="管理者パスワードを標準入力から読む"),
          language: str = typer.Option(None, "--language", help="ja | en"),
          mode: str = typer.Option(None, "--mode", help="essential | professional | expert"),
          enable_ai: bool = typer.Option(None, "--enable-ai/--no-ai"),
          yes: bool = typer.Option(False, "--yes", "-y", help="確認を省略（非対話モードでは必須）")):
    """初期セットアップ（ガイド付き）。セットアップ用コードはサーバー起動時に表示されます。

    非対話モードでは FLAGSHIP_SETUP_CODE 環境変数でコードを渡します。"""
    import os

    st = state(ctx)
    ja = st.lang == "ja"
    if server:
        st.profile.server = server.rstrip("/")
    try:
        c = st.client(require_auth=False)
        s = c.get("/setup/status")
        if s["initialized"]:
            st.out.result({"initialized": True, "changed": False},
                          lambda o: o.success("セットアップは完了しています。flagship login でログインしてください。" if ja
                                              else "Already set up. Run flagship login."))
            return
        interactive = st.interactive
        if interactive:
            st.out.out.rule("[bold]Welcome to FLAGSHIP[/]" if not st.out.plain else "Welcome to FLAGSHIP")
            st.out.out.print("知識を、もっと自由に。仕事のメモや資料を整理し、AIで必要な情報を見つけるワークスペースです。\n" if ja else
                             "Organize notes and documents, and find what you need with AI.\n")
        code = os.environ.get("FLAGSHIP_SETUP_CODE")
        if not code:
            if not interactive:
                fail(st, CliError(ec.USAGE, "request.invalid", "FLAGSHIP_SETUP_CODE が必要です"))
            code = typer.prompt("1/5 セットアップ用コード（サーバーに表示された8文字）" if ja else "1/5 Setup code", hide_input=True)
        if not admin_username:
            admin_username = typer.prompt("2/5 管理者のユーザー名" if ja else "2/5 Admin username", default="admin") \
                if interactive else None
        if password_stdin:
            password = _read_secret_stdin()
        elif interactive:
            while True:
                password = typer.prompt("   パスワード（12文字以上）" if ja else "   Password (12+ chars)", hide_input=True,
                                        confirmation_prompt=True)
                if len(password) >= 12:
                    break
                st.out.warn("12文字以上にしてください。" if ja else "Use at least 12 characters.")
        else:
            password = None
        if not admin_username or not password:
            fail(st, CliError(ec.USAGE, "request.invalid", "--admin-username と --password-stdin が必要です"))
        if interactive and language is None:
            language = typer.prompt("3/5 表示言語 (ja/en)" if ja else "3/5 Language (ja/en)", default="ja")
        if interactive and mode is None:
            st.out.out.print("   essential: かんたん（おすすめ） / professional: 詳細設定 / expert: 上級者向け" if ja else
                             "   essential (recommended) / professional / expert")
            mode = typer.prompt("4/5 操作モード" if ja else "4/5 Mode", default="essential")
        if interactive and enable_ai is None:
            enable_ai = typer.confirm("5/5 AIを使いますか？（あとから設定できます）" if ja else "5/5 Use AI? (can be set later)",
                                      default=False)
        body = {"admin_username": admin_username, "admin_password": password, "language": language or "ja",
                "ui_mode": mode or "essential", "ai_enabled": bool(enable_ai), "external_ai_sending": "ask"}
        summary = {k: v for k, v in body.items() if k != "admin_password"}
        if interactive and not yes:
            st.out.out.print("\n[bold]設定内容の確認[/]" if ja else "\n[bold]Review[/]")
            for k, v in summary.items():
                st.out.out.print(f"  {k:<20} {v}")
        require_confirmation(st, yes=yes, prompt="この内容でセットアップしますか？" if ja else "Proceed?")
        with st.out.progress("セットアップ中…"):
            r = c.post("/setup/initialize", json_body=body, headers={"X-Setup-Token": code.strip()})
        store = credentials.set_token(st.profile.name, st.profile.server, r["token"])
        save_profile(st.profile.name, server=st.profile.server)
        st.out.result({"initialized": True, **summary, "credential_store": store},
                      lambda o: o.success("セットアップが完了しました。flagship で画面を開けます。" if ja
                                          else "Setup complete. Run flagship to open the TUI."))
    except CliError as e:
        fail(st, e)
