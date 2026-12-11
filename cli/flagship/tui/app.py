"""FLAGSHIP TUI (Textual). Minimal, information-dense, no attempt to imitate Liquid Glass in the terminal.

Phase 0 scope: shell layout, status bar, navigation, Diagnostics and Settings (read) screens.
Search / Chat / Agent / Import screens are placeholders wired to the same API client.
"""
from __future__ import annotations

from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import DataTable, Input, Label, ListItem, ListView, Static

from ..client.api import CliError
from .themes import THEMES

LOGO = "FLAGSHIP"
MENU = [("search", "01", "Search Knowledge"), ("ask", "02", "Ask Documents"), ("agent", "03", "OpenCode Agent"),
        ("import", "04", "Import Documents"), ("settings", "05", "System Settings"), ("diagnostics", "06", "Diagnostics")]
STATUS_LABEL = {"ok": "正常", "warning": "注意", "error": "異常", "unconfigured": "未設定"}


def build_css(theme: str) -> str:
    t = THEMES.get(theme, THEMES["titanium_dark"])
    return f"""
    Screen {{ background: {t['bg']}; color: {t['text']}; }}
    #topbar {{ height: 1; background: {t['surface']}; color: {t['muted']}; padding: 0 1; }}
    #body {{ height: 1fr; }}
    #sidebar {{ width: 30; background: {t['surface']}; border-right: solid {t['border']}; padding: 1 0; }}
    #sidebar > .section {{ color: {t['muted']}; padding: 0 2; text-style: bold; }}
    ListView {{ background: {t['surface']}; }}
    ListItem {{ padding: 0 2; color: {t['muted']}; background: {t['surface']}; }}
    ListItem.-highlight {{ color: {t['accent_strong']}; background: {t['panel']}; text-style: bold; }}
    #main {{ padding: 1 2; }}
    #title {{ text-style: bold; color: {t['accent_strong']}; margin-bottom: 1; }}
    #content {{ height: 1fr; }}
    #prompt {{ dock: bottom; margin: 0 2 1 2; border: tall {t['border']}; background: {t['panel']}; }}
    #prompt:focus {{ border: tall {t['accent']}; }}
    #keys {{ dock: bottom; height: 1; color: {t['muted']}; padding: 0 2; }}
    DataTable {{ background: {t['bg']}; }}
    .ok {{ color: {t['ok']}; }} .warning {{ color: {t['warn']}; }} .error {{ color: {t['error']}; }}
    .unconfigured {{ color: {t['muted']}; }}
    """


class FlagshipTUI(App):
    TITLE = "FLAGSHIP"
    BINDINGS = [
        Binding("ctrl+k", "focus_search", "Search"),
        Binding("ctrl+n", "new_note", "New Note"),
        Binding("ctrl+s", "save", "Save", show=False),
        Binding("escape", "back", "Back"),
        Binding("question_mark", "help", "Help"),
        Binding("ctrl+c", "cancel", "Cancel", priority=True),
        Binding("ctrl+q", "quit", "Quit"),
    ]  # Ctrl+P (command palette) is provided by Textual.

    def __init__(self, state, theme: str = "titanium_dark"):
        self.CSS = build_css(theme)
        super().__init__()
        self.st = state
        self.client = None
        self._busy = None

    def compose(self) -> ComposeResult:
        yield Static("○ Connecting…", id="topbar")
        with Horizontal(id="body"):
            with Vertical(id="sidebar"):
                yield Static(LOGO, classes="section")
                yield Static("")
                yield Static("WORKSPACE", classes="section")
                yield ListView(*[ListItem(Label(f"{num}  {label}"), id=f"nav-{key}") for key, num, label in MENU],
                               id="nav")
            with Vertical(id="main"):
                yield Static("", id="title")
                yield VerticalScroll(id="content")
                yield Static("Enter ↵   Ctrl+K Search   Ctrl+P Commands   ? Help   Ctrl+Q Quit", id="keys")
                yield Input(placeholder="❯ Ask your knowledge base…", id="prompt")

    def on_mount(self) -> None:
        self.show("search")
        self.load_status()

    # ---------- data ----------
    @work(thread=True, exclusive=True, group="status")
    def load_status(self) -> None:
        try:
            self.client = self.st.client(require_auth=False)
            h = self.client.get("/system/health")
            me = self.client.get("/auth/me") if self.client.authenticated else None
            who = me["username"] if me else "未ログイン（flagship login）"
            text = f"● Core connected   v{h['version']}   {self.st.profile.server}   {who}"
        except CliError as e:
            text = f"✕ {e.title} — {e.resolution}"
        self.call_from_thread(self.query_one("#topbar", Static).update, text)

    @work(thread=True, exclusive=True, group="screen")
    def load_diagnostics(self) -> None:
        try:
            r = self.st.client().post("/system/diagnostics")
            from rich.console import Group
            from rich.table import Table
            from rich.text import Text
            colors = {"ok": "green", "warning": "yellow", "error": "red", "unconfigured": "grey50"}
            t = Table(box=None, show_header=True, header_style="bold", pad_edge=False, expand=True)
            t.add_column("状態", no_wrap=True, width=6)
            t.add_column("項目", no_wrap=True)
            t.add_column("内容", ratio=1)
            for c in r["checks"]:
                body = Text(c["summary"])
                if c.get("remediation"):
                    body.append("\n→ " + c["remediation"], style="grey62")
                t.add_row(Text(STATUS_LABEL[c["status"]], style=colors[c["status"]]), c["id"], body)
            text = Group(Text(f"総合: {STATUS_LABEL[r['overall']]}\n", style="bold"), t)
        except CliError as e:
            text = f"{e.title}\n{e.cause}\n→ {e.resolution}"
        self.call_from_thread(self._set_content, text)

    @work(thread=True, exclusive=True, group="screen")
    def load_settings(self) -> None:
        try:
            data = self.st.client().get("/settings", params={"mode": "essential"})
            fmt = lambda v: "オン" if v is True else "オフ" if v is False else "—" if v is None else str(v)  # noqa: E731
            rows = [(i["label"], fmt(i["value"]), i["source"] + (" · locked" if i["locked_by"] else ""))
                    for i in data["items"]]
            self.call_from_thread(self._set_table, ("設定", "値", "適用元"), rows)
        except CliError as e:
            self.call_from_thread(self._set_content, f"{e.title}\n{e.cause}\n→ {e.resolution}")

    # ---------- view helpers ----------
    def _set_content(self, text) -> None:
        scroll = self.query_one("#content", VerticalScroll)
        scroll.remove_children()
        scroll.mount(Static(text))

    def _set_table(self, cols, rows) -> None:
        scroll = self.query_one("#content", VerticalScroll)
        scroll.remove_children()
        t = DataTable(zebra_stripes=False, cursor_type="row")
        t.add_columns(*cols)
        t.add_rows(rows)
        scroll.mount(t)

    def show(self, key: str) -> None:
        label = dict((k, l) for k, _, l in MENU)[key]
        nav = self.query_one("#nav", ListView)
        idx = [k for k, _, _ in MENU].index(key)
        if nav.index != idx:
            nav.index = idx
        self.query_one("#title", Static).update(label)
        if key == "diagnostics":
            self._set_content("診断中…")
            self.load_diagnostics()
        elif key == "search":
            self._set_content("読み込み中…")
            self.load_recent()
        elif key == "settings":
            self._set_content("読み込み中…  詳細な変更は flagship config または GUI の設定画面から行えます。")
            self.load_settings()
        else:
            self._set_content(f"{label} は準備中です。")

    # ---------- events / actions ----------
    def on_list_view_selected(self, event: ListView.Selected) -> None:
        self.show(event.item.id.removeprefix("nav-"))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        q = event.value.strip()
        if q:
            self.show("search")
            self.load_search(q)
        event.input.value = ""

    @work(thread=True, exclusive=True, group="screen")
    def load_search(self, q: str) -> None:
        from rich.console import Group
        from rich.text import Text
        try:
            r = self.st.client().get("/search", params={"q": q, "limit": 50})
            parts = [Text(f"「{q}」 {r['total']} 件\n", style="bold")]
            for it in r["items"]:
                line = Text(f"#{it['id']}  ", style="grey50")
                for i, seg in enumerate(it["title_highlight"].replace("\x03", "\x02").split("\x02")):
                    line.append(seg, style="bold reverse" if i % 2 else "bold")
                line.append(f"   {it['category']}", style="grey50")
                snip = Text("    ")
                for i, seg in enumerate(it["snippet"].replace("\x03", "\x02").split("\x02")):
                    snip.append(seg, style="reverse" if i % 2 else "grey70")
                parts += [line, snip, Text("")]
            if not r["items"]:
                parts.append(Text("一致する項目はありません。", style="grey50"))
            self.call_from_thread(self._set_content, Group(*parts))
        except CliError as e:
            self.call_from_thread(self._set_content, f"{e.title}\n{e.cause}\n→ {e.resolution}")

    @work(thread=True, exclusive=True, group="screen")
    def load_recent(self) -> None:
        try:
            data = self.st.client().get("/notes", params={"limit": 30})
            rows = [(str(n["id"]), n["title"] or "(無題)", n["category"], (n["updated_at"] or "")[:16].replace("T", " "))
                    for n in data["items"]]
            if rows:
                self.call_from_thread(self._set_table, ("ID", "最近のメモ", "カテゴリ", "更新"), rows)
            else:
                self.call_from_thread(self._set_content, "メモはまだありません。下の入力欄で検索、または flagship note add で登録できます。")
        except CliError as e:
            self.call_from_thread(self._set_content, f"{e.title}\n{e.cause}\n→ {e.resolution}")

    def action_focus_search(self) -> None:
        self.query_one("#prompt", Input).focus()

    def action_new_note(self) -> None:
        self.notify("メモの作成は GUI または flagship note add で行えます。", title="新規メモ")

    def action_save(self) -> None:
        pass

    def action_back(self) -> None:
        self.query_one("#nav", ListView).focus()

    def action_help(self) -> None:
        self.notify("Ctrl+K 検索 / Ctrl+P コマンド / Ctrl+N 新規メモ / Tab 移動 / Esc 戻る / Ctrl+Q 終了", title="Help",
                    timeout=8)

    def action_cancel(self) -> None:
        cancelled = self.workers.cancel_group(self, "screen")
        self.notify("処理を中止しました。" if cancelled else "中止する処理はありません。終了は Ctrl+Q です。")


def run_tui(state) -> None:
    theme = "titanium_dark"
    try:
        c = state.client(require_auth=False)
        if c.authenticated:
            items = c.get("/settings", params={"mode": "essential", "q": "cli.theme"})["items"]
            theme = next((i["value"] for i in items if i["key"] == "cli.theme"), theme)
    except CliError:
        pass
    FlagshipTUI(state, theme).run()
