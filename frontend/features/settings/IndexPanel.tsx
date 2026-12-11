import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type ModelInfo, type ProviderInfo } from "../../app/api";
import { useT } from "../../app/i18n";
import { useStore } from "../../app/store";
import { Button, Sheet, StatusDot } from "../../design-system/controls";
import { Icon } from "../../design-system/Icon";

type Status = { enabled: boolean; available: boolean; provider: string; model: string; dims: number | null; total: number;
  indexed: number; pending: number; chunks: number; running: boolean; last_error: string | null };

export function IndexPanel() {
  const t = useT();
  const { me, toast, effective } = useStore();
  const admin = me.role === "admin";
  const [s, setS] = useState<Status | null>(null);
  const [ollama, setOllama] = useState<{ provider: ProviderInfo | null; models: ModelInfo[] } | null>(null);
  const [pull, setPull] = useState<{ state: string; completed?: number; total?: number } | null>(null);
  const [confirm, setConfirm] = useState(false);
  const load = useCallback(() => api<Status>("GET", "/index/status").then(setS).catch(() => undefined), []);

  useEffect(() => { load(); const h = setInterval(load, 3000); return () => clearInterval(h); }, [load, effective["search.semantic"], effective["search.embedding_provider"]]);
  useEffect(() => {
    if (s?.provider !== "ollama") return;
    api<{ items: ProviderInfo[] }>("GET", "/providers").then(async (r) => {
      const pr = r.items.find((p) => p.kind === "ollama") ?? null;
      const models = pr ? (await api<{ items: ModelInfo[] }>("GET", `/providers/${pr.id}/models`).catch(() => ({ items: [] }))).items : [];
      setOllama({ provider: pr, models });
    }).catch(() => undefined);
  }, [s?.provider, pull?.state]);

  async function startPull(pr: ProviderInfo, model: string) {
    try {
      await api("POST", `/providers/${pr.id}/pull`, { model });
      const poll = setInterval(async () => {
        const j = await api<any>("GET", `/providers/${pr.id}/pull`);
        setPull(j);
        if (j.state !== "running") {
          clearInterval(poll);
          if (j.state === "done") toast({ text: t("index.pulled"), sub: model });
          else toast({ tone: "err", text: j.error ?? "error" });
        }
      }, 1000);
      setPull({ state: "running" });
    } catch (e) { toast({ tone: "err", text: (e as ApiError).body.title, sub: (e as ApiError).body.resolution }); }
  }

  if (!s) return null;
  const pct = s.total ? Math.round((s.indexed / s.total) * 100) : 100;
  const state = !s.enabled ? "unconfigured" : s.last_error ? "error" : s.pending ? "warning" : "ok";
  const where = { local: t("providers.local"), ollama: "Ollama", openrouter: "OpenRouter" }[s.provider] ?? s.provider;
  const note = { local: t("index.localNote"), ollama: t("index.ollamaNote"), openrouter: t("index.openrouterNote") }[s.provider];
  const wanted = s.provider === "ollama" ? s.model : null;
  const hasModel = !!wanted && !!ollama?.models.some((m) => m.id === wanted || m.id === `${wanted}:latest` || m.id.split(":")[0] === wanted);

  return (
    <div className="providers">
      <div className="index-card">
        <div className="index-card__head">
          <div className="provider-hero__mark index-mark"><Icon name="sparkle" size={20} stroke={1.6} /></div>
          <div className="provider-hero__text">
            <strong>{t("index.title")}</strong>
            <span>{s.enabled ? `${t("index.where")}: ${where} · ${s.model}` : t("index.off")}</span>
          </div>
          <span className="provider-card__status"><StatusDot status={state} />
            {!s.enabled ? t("status.unconfigured") : s.running ? t("index.building") : s.pending ? t("index.pending") : s.last_error ? t("status.error") : t("index.ready")}
          </span>
        </div>
        {s.enabled && (<>
          <div className="meter" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
            <span style={{ width: `${pct}%` }} className={s.running ? "is-running" : ""} />
          </div>
          <div className="index-card__meta">
            <span>{t("index.progress", { done: String(s.indexed), total: String(s.total) })}</span>
            <span>{t("index.chunks", { n: String(s.chunks) })}</span>
            {s.dims && <span>{t("index.dims", { n: String(s.dims) })}</span>}
            {admin && <button className="btn btn--plain btn--sm" onClick={() => setConfirm(true)}><Icon name="reset" size={12} /> {t("index.rebuild")}</button>}
          </div>
          {note && <p className="index-card__note"><Icon name={s.provider === "openrouter" ? "warn" : "shield"} size={13} /> {note}</p>}
          {s.last_error && <IndexError code={s.last_error} />}
          {s.provider === "ollama" && ollama && !ollama.provider && <p className="provider-card__error"><Icon name="info" size={13} /> {t("index.noOllama")}</p>}
          {s.provider === "ollama" && ollama?.provider && !hasModel && admin && (
            <div className="index-pull">
              <span>{t("index.missing", { model: wanted! })}</span>
              {pull?.state === "running"
                ? <span className="mono">{t("index.pulling", { pct: String(pull.total ? Math.round(((pull.completed ?? 0) / pull.total) * 100) : 0) })}</span>
                : <Button size="sm" variant="prominent" onClick={() => startPull(ollama.provider!, wanted!)}>{t("index.pull", { model: wanted! })}</Button>}
            </div>
          )}
        </>)}
      </div>
      <Sheet open={confirm} onClose={() => setConfirm(false)} label={t("index.rebuildTitle")} width={440}>
        <h2>{t("index.rebuildTitle")}</h2><p>{t("index.rebuildBody")}</p>
        <div className="sheet__actions">
          <Button onClick={() => setConfirm(false)}>{t("common.cancel")}</Button>
          <Button variant="prominent" onClick={async () => { setConfirm(false); await api("POST", "/index/rebuild", { confirm: true }); load(); }}>{t("index.rebuild")}</Button>
        </div>
      </Sheet>
    </div>
  );
}

function IndexError({ code }: { code: string }) {
  // Plain-language message for an error code, from the shared error catalog (Core /errors/{code}).
  const t = useT();
  const [msg, setMsg] = useState<{ title: string; resolution: string } | null>(null);
  useEffect(() => {
    api<{ title: string; resolution: string }>("GET", `/errors/${encodeURIComponent(code)}`).then(setMsg).catch(() => undefined);
  }, [code]);
  return <p className="provider-card__error"><Icon name="warn" size={13} /> <b>{msg?.title ?? t("status.error")}</b> {msg?.resolution ?? code}</p>;
}
