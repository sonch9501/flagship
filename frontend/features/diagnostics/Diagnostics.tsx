import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../../app/api";
import { useT } from "../../app/i18n";
import { useStore } from "../../app/store";
import { Button, Spinner, StatusDot } from "../../design-system/controls";
import { ErrorPanel } from "../../components/ErrorPanel";

type Check = { id: string; status: string; summary: string; remediation?: string; detail?: any };
type Report = { overall: string; generated_at: string; version: string; checks: Check[] };

const NAMES: Record<string, [string, string]> = {
  core: ["FLAGSHIP Core", "FLAGSHIP Core"], database: ["データベース", "Database"], storage: ["保存先", "Storage"],
  disk_usage: ["ディスク容量", "Disk usage"], search_engine: ["検索エンジン", "Search engine"], rag_index: ["検索データ", "RAG index"],
  llm_gateway: ["AIゲートウェイ", "LLM Gateway"], external_ai_providers: ["外部AIサービス", "AI providers"],
  opencode_server: ["OpenCode", "OpenCode"], mcp_connections: ["MCP接続", "MCP"], backup_status: ["バックアップ", "Backup"],
  network: ["ネットワーク", "Network"], application_version: ["バージョン", "Version"],
};

export function Diagnostics() {
  const t = useT();
  const { effective } = useStore();
  const en = effective["general.language"] === "en";
  const expert = effective["general.ui_mode"] === "expert";
  const [r, setR] = useState<Report | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const run = useCallback(async () => {
    setBusy(true); setErr(null);
    try { setR(await api<Report>("POST", "/system/diagnostics")); } catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  }, []);
  useEffect(() => { run(); }, [run]);

  async function exportReport(kind: "json" | "txt") {
    const body = kind === "json" ? JSON.stringify(r, null, 2) : await api<string>("POST", "/system/diagnostics?format=text", undefined, { text: true });
    const url = URL.createObjectURL(new Blob([body], { type: kind === "json" ? "application/json" : "text/plain" }));
    const a = document.createElement("a"); a.href = url; a.download = `flagship-diagnostics.${kind}`; a.click(); URL.revokeObjectURL(url);
  }

  return (
    <div className="page page--narrow">
      <header className="pagehead">
        <h1>{t("diag.title")}</h1>
        <div className="pagehead__actions">
          <Button size="sm" icon="download" onClick={() => exportReport("txt")} disabled={!r}>{t("diag.export")}</Button>
          <Button size="sm" variant="prominent" onClick={run} disabled={busy}>{busy ? "…" : t("diag.run")}</Button>
        </div>
      </header>
      {err && <ErrorPanel error={err} onRetry={run} showDetail={expert} />}
      {!r && !err && <div className="center"><Spinner /></div>}
      {r && (<>
        <div className={`overall overall--${r.overall}`}>
          <StatusDot status={r.overall} />
          <span>{t("diag.overall")}</span>
          <strong>{t(`status.${r.overall}`)}</strong>
          <span className="muted mono">{new Date(r.generated_at).toLocaleTimeString()}</span>
        </div>
        <div className="group">
          {r.checks.map((c) => (
            <div key={c.id} className="row row--diag">
              <StatusDot status={c.status} />
              <div className="row__text">
                <div className="row__label">{(NAMES[c.id] ?? [c.id, c.id])[en ? 1 : 0]}{expert && <code className="keychip mono">{c.id}</code>}</div>
                <div className="row__desc">{c.summary}</div>
                {c.remediation && <div className="row__fix">→ {c.remediation}</div>}
                {expert && c.detail && <pre className="row__detail mono">{JSON.stringify(c.detail)}</pre>}
              </div>
              <span className={`statuslabel statuslabel--${c.status}`}>{t(`status.${c.status}`)}</span>
            </div>
          ))}
        </div>
      </>)}
    </div>
  );
}
