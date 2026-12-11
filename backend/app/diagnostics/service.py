"""System diagnostics. Every check returns status ok | warning | error | unconfigured,
with plain-language summary, probable cause and remediation. Credentials are never included."""
from __future__ import annotations

import platform
import shutil
import time
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.version import API_VERSION, APP_VERSION

MSG = {
    "ja": {
        "core": "FLAGSHIP Core は稼働しています。",
        "db_ok": "データベースに接続できます。", "db_err": "データベースに接続できません。",
        "db_fix": "データベースが起動しているか、接続先（FLAGSHIP_DATABASE_URL）を確認してください。",
        "storage_ok": "保存先に書き込めます。", "storage_err": "保存先に書き込めません。",
        "storage_fix": "保存先フォルダの場所と書き込み権限を確認してください。",
        "disk_ok": "空き容量は十分です。", "disk_warn": "空き容量が少なくなっています。",
        "disk_fix": "不要なファイルを削除するか、保存先を変更してください。",
        "search_ok": "全文検索は利用できます（{n} 件）。", "search_err": "全文検索の索引を読み込めません。",
        "search_fix": "flagship doctor --verbose で詳細を確認し、FLAGSHIP を再起動してください。",
        "prov_ok": "AIサービスに接続済みです（{n} 件）。", "prov_bad": "AIサービスに接続できません: {names}",
        "prov_fix": "設定 → AIサービス で接続テストを実行し、APIキーを確認してください。",
        "prov_off": "AIサービスは登録されていますが、すべて無効です。", "llm_ready": "AIを利用できます。",
        "rag_off": "意味で検索（ベクトル検索）はオフです。", "rag_unavail": "ベクトル検索の拡張を読み込めません。",
        "rag_unavail_fix": "FLAGSHIP.command から起動し直してください。",
        "rag_err": "検索データの作成に失敗しています。", "rag_err_fix": "設定 → 検索 で状態を確認してください（Ollama の起動・モデルの取得など）。",
        "rag_pending": "検索データを作成中です（{indexed}/{total}）。", "rag_ok": "検索データは最新です（{indexed} 件・{provider}）。",
        "llm_off": "AIは使用しない設定です。メモと検索はAIなしで利用できます。",
        "llm_on": "AIは有効ですが、AIサービスがまだ接続されていません。",
        "llm_fix": "設定 → AIサービス から接続を追加してください。",
        "opencode_none": "OpenCodeは接続されていません。",
        "opencode_set": "OpenCodeの接続先は設定済みです（接続確認は Phase 7 で提供予定）。",
        "mcp": "MCP接続はありません。",
        "backup_off": "自動バックアップがオフです。", "backup_fix": "設定 → バックアップ で自動バックアップを有効にしてください。",
        "backup_ok": "最新のバックアップ: {when}（UTC）", "backup_stale": "自動バックアップが期限どおりに作成されていません。",
        "backup_stale_fix": "FLAGSHIP が起動していたか確認し、設定 → バックアップ で「今すぐバックアップ」を実行してください。",
        "backup_err": "前回の自動バックアップに失敗しました。", "backup_err_fix": "保存先の空き容量と書き込み権限を確認してください。",
        "net_ok": "ネットワーク設定に問題はありません。",
        "net_tls": "通信の証明書確認（TLS）がオフになっています。", "net_tls_fix": "安全のため、設定 → ネットワーク で再度オンにしてください。",
        "version": "バージョン {v}",
    },
    "en": {
        "core": "FLAGSHIP Core is running.",
        "db_ok": "Database is reachable.", "db_err": "Database is not reachable.",
        "db_fix": "Check that the database is running and FLAGSHIP_DATABASE_URL is correct.",
        "storage_ok": "Data directory is writable.", "storage_err": "Data directory is not writable.",
        "storage_fix": "Check the data directory location and permissions.",
        "disk_ok": "Enough free disk space.", "disk_warn": "Disk space is running low.",
        "disk_fix": "Free up space or change the data directory.",
        "search_ok": "Full-text search is available ({n} items).", "search_err": "Cannot read the search index.",
        "search_fix": "Check flagship doctor --verbose and restart FLAGSHIP.",
        "prov_ok": "AI providers connected ({n}).", "prov_bad": "Cannot reach AI provider: {names}",
        "prov_fix": "Run a connection test in Settings → AI Providers and check the API key.",
        "prov_off": "AI providers are registered but all disabled.", "llm_ready": "AI is available.",
        "rag_off": "Semantic search is off.", "rag_unavail": "Cannot load the vector extension.",
        "rag_unavail_fix": "Start FLAGSHIP via FLAGSHIP.command.",
        "rag_err": "Building the search index is failing.", "rag_err_fix": "Check Settings → Search (Ollama running, model downloaded, …).",
        "rag_pending": "Building the search index ({indexed}/{total}).", "rag_ok": "Search index is up to date ({indexed} items, {provider}).",
        "llm_off": "AI is disabled. Notes and search work without AI.",
        "llm_on": "AI is enabled but no provider is connected.",
        "llm_fix": "Add a provider in Settings → AI Providers.",
        "opencode_none": "OpenCode is not connected.",
        "opencode_set": "OpenCode endpoint is set (connectivity check arrives in Phase 7).",
        "mcp": "No MCP connections.",
        "backup_off": "Automatic backup is off.", "backup_fix": "Enable it in Settings → Backup.",
        "backup_ok": "Latest backup: {when} (UTC)", "backup_stale": "Automatic backups are overdue.",
        "backup_stale_fix": "Make sure FLAGSHIP is running, then run Back Up Now in Settings → Backup.",
        "backup_err": "The last automatic backup failed.", "backup_err_fix": "Check free space and write permission of the data folder.",
        "net_ok": "Network settings look fine.",
        "net_tls": "TLS verification is disabled.", "net_tls_fix": "Re-enable it in Settings → Network.",
        "version": "Version {v}",
    },
}


def _c(cid, status, summary, cause=None, remediation=None, detail=None):
    d = {"id": cid, "status": status, "summary": summary}
    if cause:
        d["cause"] = cause
    if remediation:
        d["remediation"] = remediation
    if detail:
        d["detail"] = detail
    return d


def run(db: Session, *, data_dir: Path, settings: dict, lang: str, started_at: float, include_detail: bool,
        backup_error: str | None = None, index_status: dict | None = None) -> dict:
    m = MSG.get(lang, MSG["ja"])
    val = lambda k: settings[k]["value"]  # noqa: E731
    checks = [_c("core", "ok", m["core"], detail={"uptime_sec": int(time.time() - started_at)} if include_detail else None)]
    try:
        db.execute(text("SELECT 1"))
        checks.append(_c("database", "ok", m["db_ok"], detail={"dialect": db.bind.dialect.name} if include_detail else None))
    except Exception as e:  # noqa: BLE001
        checks.append(_c("database", "error", m["db_err"], remediation=m["db_fix"],
                         detail={"error_type": type(e).__name__} if include_detail else None))
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        probe = data_dir / ".write-probe"
        probe.write_text("ok")
        probe.unlink()
        checks.append(_c("storage", "ok", m["storage_ok"]))
    except OSError as e:
        checks.append(_c("storage", "error", m["storage_err"], remediation=m["storage_fix"],
                         detail={"errno": e.errno} if include_detail else None))
    try:
        du = shutil.disk_usage(data_dir)
        free_ratio = du.free / du.total
        st = "ok" if free_ratio >= 0.10 else "warning"
        checks.append(_c("disk_usage", st, m["disk_ok"] if st == "ok" else m["disk_warn"],
                         remediation=None if st == "ok" else m["disk_fix"],
                         detail={"free_percent": round(free_ratio * 100, 1), "free_gb": round(du.free / 1e9, 1)}))
    except OSError:
        checks.append(_c("disk_usage", "warning", m["disk_warn"]))
    try:
        n_notes = db.execute(text("SELECT count(*) FROM notes WHERE deleted_at IS NULL")).scalar() or 0
        db.execute(text("SELECT count(*) FROM notes_fts")).scalar()
        checks.append(_c("search_engine", "ok", m["search_ok"].format(n=n_notes)))
    except Exception:  # noqa: BLE001
        checks.append(_c("search_engine", "error", m["search_err"], remediation=m["search_fix"]))
    if index_status is None or not index_status.get("enabled"):
        checks.append(_c("rag_index", "unconfigured", m["rag_off"]))
    elif not index_status.get("available"):
        checks.append(_c("rag_index", "error", m["rag_unavail"], remediation=m["rag_unavail_fix"]))
    elif index_status.get("last_error"):
        checks.append(_c("rag_index", "error", m["rag_err"], remediation=m["rag_err_fix"],
                         detail={"code": index_status["last_error"]} if include_detail else None))
    elif index_status.get("pending"):
        checks.append(_c("rag_index", "warning", m["rag_pending"].format(**index_status)))
    else:
        checks.append(_c("rag_index", "ok", m["rag_ok"].format(**index_status)))
    prov = db.execute(text("SELECT name, enabled, last_test_ok FROM providers")).all()
    active = [r for r in prov if r[1]]
    if prov:
        bad = [r[0] for r in active if r[2] is False]
        if bad:
            checks.append(_c("external_ai_providers", "error", m["prov_bad"].format(names=", ".join(bad)), remediation=m["prov_fix"]))
        elif active:
            checks.append(_c("external_ai_providers", "ok", m["prov_ok"].format(n=len(active))))
        else:
            checks.append(_c("external_ai_providers", "warning", m["prov_off"]))
    if val("ai_providers.enabled"):
        checks.append(_c("llm_gateway", "ok" if active else "warning", m["llm_ready"] if active else m["llm_on"],
                         remediation=None if active else m["llm_fix"]))
        if not prov:
            checks.append(_c("external_ai_providers", "unconfigured", m["llm_on"], remediation=m["llm_fix"]))
    elif prov:
        checks.append(_c("llm_gateway", "unconfigured", m["llm_off"]))
    else:
        checks.append(_c("llm_gateway", "unconfigured", m["llm_off"]))
        checks.append(_c("external_ai_providers", "unconfigured", m["llm_off"]))
    checks.append(_c("opencode_server", "warning" if val("opencode.endpoint") else "unconfigured",
                     m["opencode_set"] if val("opencode.endpoint") else m["opencode_none"]))
    checks.append(_c("mcp_connections", "unconfigured", m["mcp"]))
    from ..core import backup as bk
    last = bk.last_any(bk.Paths(data_dir))
    when = (last or {}).get("created_at")
    if backup_error:
        checks.append(_c("backup_status", "error", m["backup_err"], remediation=m["backup_err_fix"],
                         detail={"error": backup_error} if include_detail else None))
    elif not val("backup.enabled"):
        checks.append(_c("backup_status", "warning", m["backup_off"], remediation=m["backup_fix"],
                         detail={"last": when} if include_detail else None))
    else:
        import datetime as _dt
        age = (_dt.datetime.now(_dt.timezone.utc) - _dt.datetime.fromisoformat(when)) if when else None
        limit = _dt.timedelta(days=2 if val("backup.frequency") == "daily" else 8)
        if age is not None and age <= limit:
            checks.append(_c("backup_status", "ok", m["backup_ok"].format(when=when[:16].replace("T", " "))))
        else:
            checks.append(_c("backup_status", "warning", m["backup_stale"], remediation=m["backup_stale_fix"]))
    if val("network.tls_verify"):
        checks.append(_c("network", "ok", m["net_ok"]))
    else:
        checks.append(_c("network", "warning", m["net_tls"], remediation=m["net_tls_fix"]))
    checks.append(_c("application_version", "ok", m["version"].format(v=APP_VERSION)))
    order = {"error": 3, "warning": 2, "unconfigured": 1, "ok": 0}
    overall = max((c["status"] for c in checks if c["status"] != "unconfigured"), key=order.get, default="ok")
    return {"overall": overall, "version": APP_VERSION, "api_version": API_VERSION,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "host": {"platform": platform.system(), "python": platform.python_version()} if include_detail else None,
            "checks": checks}


def to_text(report: dict, status_labels: dict) -> str:
    lines = [f"FLAGSHIP Diagnostics — {report['generated_at']}  overall: {status_labels.get(report['overall'], report['overall'])}", ""]
    for c in report["checks"]:
        lines.append(f"[{status_labels.get(c['status'], c['status'])}] {c['id']}: {c['summary']}")
        if c.get("remediation"):
            lines.append(f"    → {c['remediation']}")
    return "\n".join(lines) + "\n"


def system_info(*, initialized: bool, started_at: float, build: str) -> dict:
    return {"name": "FLAGSHIP Core", "version": APP_VERSION, "api_version": API_VERSION, "build": build,
            "initialized": initialized, "uptime_sec": int(time.time() - started_at),
            "platform": platform.system()}
