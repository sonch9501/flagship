import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError, type ModelInfo, type ProviderInfo, type TestResult } from "../../app/api";
import { useT } from "../../app/i18n";
import { useStore } from "../../app/store";
import { Badge, Button, Sheet, Spinner, StatusDot, Switch } from "../../design-system/controls";
import { Icon } from "../../design-system/Icon";

const KEY_URL = "https://openrouter.ai/settings/keys";

function money(v: number | null | undefined) { return v === null || v === undefined ? "—" : `$${v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`; }
function ctx(n: number | null) { return !n ? "—" : n >= 1_000_000 ? `${(n / 1_000_000).toFixed(n % 1_000_000 ? 1 : 0)}M` : `${Math.round(n / 1000)}K`; }
function price(m: ModelInfo, free: string) {
  if (m.free) return free;
  const f = (v: number | null) => (v === null ? "—" : v < 1 ? v.toFixed(2) : v.toFixed(v % 1 ? 2 : 0));
  return `$${f(m.prompt_per_mtok)} / $${f(m.completion_per_mtok)}`;
}

export function ProvidersPanel() {
  const t = useT();
  const { me, toast } = useStore();
  const admin = me.role === "admin";
  const [items, setItems] = useState<ProviderInfo[] | null>(null);
  const [connect, setConnect] = useState(false);
  const [picker, setPicker] = useState<ProviderInfo | null>(null);
  const [tests, setTests] = useState<Record<number, TestResult | "busy" | ApiError>>({});
  const [removing, setRemoving] = useState<ProviderInfo | null>(null);
  const load = useCallback(() => api<{ items: ProviderInfo[] }>("GET", "/providers").then((r) => setItems(r.items)), []);
  useEffect(() => { load().catch(() => setItems([])); }, [load]);

  async function test(p: ProviderInfo) {
    setTests((s) => ({ ...s, [p.id]: "busy" }));
    try { const r = await api<TestResult>("POST", `/providers/${p.id}/test`); setTests((s) => ({ ...s, [p.id]: r })); }
    catch (e) { setTests((s) => ({ ...s, [p.id]: e as ApiError })); }
    load();
  }

  async function connectOllama() {
    try { await api("POST", "/providers", { kind: "ollama" }); toast({ text: t("providers.ok"), sub: "Ollama" }); load(); }
    catch (e) { const err = e as ApiError; toast({ tone: "err", text: err.body.title, sub: err.body.code === "provider.ollama_unreachable" ? t("providers.ollamaNotRunning") : err.body.resolution }); }
  }

  if (!items) return <div className="center"><Spinner /></div>;
  const hasOR = items.some((p) => p.kind === "openrouter");
  const hasOllama = items.some((p) => p.kind === "ollama");
  return (
    <div className="providers">
      {!hasOllama && (
        <div className="provider-hero">
          <div className="provider-hero__mark ollama-mark"><Icon name="display" size={20} stroke={1.5} /></div>
          <div className="provider-hero__text"><strong>Ollama</strong><span>{t("providers.ollamaDesc")}</span></div>
          {admin ? <Button onClick={connectOllama}>{t("providers.connectOllama")}</Button> : <span className="muted">{t("providers.adminOnly")}</span>}
        </div>
      )}
      {!hasOR && (
        <div className="provider-hero">
          <div className="provider-hero__mark"><Icon name="sparkle" size={22} stroke={1.5} /></div>
          <div className="provider-hero__text">
            <strong>OpenRouter</strong>
            <span>{t("providers.orDesc")}</span>
          </div>
          {admin ? <Button variant="prominent" onClick={() => setConnect(true)}>{t("providers.connectOR")}</Button>
            : <span className="muted">{t("providers.adminOnly")}</span>}
        </div>
      )}
      {items.map((p) => {
        const r = tests[p.id];
        const status = r === "busy" ? "unconfigured" : r instanceof ApiError || p.last_test_ok === false ? "error" : p.last_test_ok ? "ok" : "unconfigured";
        return (
          <div key={p.id} className="provider-card">
            <div className="provider-card__head">
              <div className={`provider-hero__mark provider-hero__mark--sm${p.kind === "ollama" ? " ollama-mark" : ""}`}><Icon name={p.kind === "ollama" ? "display" : "sparkle"} size={16} stroke={1.6} /></div>
              <div className="provider-card__title">
                <strong>{p.name}{p.kind === "ollama" && <Badge tone="ok">{t("providers.local")}</Badge>}</strong>
                <span className="mono muted">{p.kind === "ollama" ? p.base_url : p.api_key_hint}</span>
              </div>
              <span className="provider-card__status"><StatusDot status={status} />{t(`status.${status}`)}</span>
            </div>
            <div className="provider-card__grid">
              <div><span>{t("providers.defaultModel")}</span><b className="mono">{p.default_model || "—"}</b></div>
              {r && r !== "busy" && !(r instanceof ApiError) && (r as any).embedding_models && (
                <div><span>{t("providers.embedModels")}</span><b className="mono">{(r as any).embedding_models.join(", ") || "—"}</b></div>)}
              {r && r !== "busy" && !(r instanceof ApiError) && r.key && (<>
                <div><span>{t("providers.remaining")}</span><b>{r.key.limit === null ? t("providers.unlimited") : `${money(r.key.limit_remaining)} / ${money(r.key.limit)}`}</b></div>
                <div><span>{t("providers.usage")}</span><b>{money(r.key.usage)}</b></div>
                <div><span>{t("providers.models")}</span><b>{r.models_count.toLocaleString()}</b></div>
              </>)}
              {!r && <div><span>{t("providers.lastTest")}</span><b>{p.last_test_at ? new Date(p.last_test_at).toLocaleString() : t("providers.never")}</b></div>}
            </div>
            {r instanceof ApiError && <p className="provider-card__error"><Icon name="warn" size={13} /> <b>{r.body.title}</b> {r.body.resolution}</p>}
            <div className="provider-card__actions">
              <Button size="sm" onClick={() => test(p)} disabled={r === "busy"}>{r === "busy" ? t("providers.testing") : t("providers.test")}</Button>
              {admin && <Button size="sm" onClick={() => setPicker(p)}>{t("providers.chooseModel")}</Button>}
              {admin && <Button size="sm" variant="plain" onClick={() => setRemoving(p)}>{t("providers.remove")}</Button>}
            </div>
          </div>
        );
      })}

      <ConnectSheet open={connect} onClose={() => setConnect(false)} onConnected={(p) => { setConnect(false); load(); setPicker(p); }} />
      {picker && <ModelPicker provider={picker} onClose={() => { setPicker(null); load(); }} />}
      <Sheet open={!!removing} onClose={() => setRemoving(null)} label="remove" width={420}>
        {removing && (<>
          <div className="sheet__icon sheet__icon--warn"><Icon name="warn" size={22} /></div>
          <h2>{t("providers.removeConfirm", { name: removing.name })}</h2>
          <p>{t("providers.removeBody")}</p>
          <div className="sheet__actions">
            <Button onClick={() => setRemoving(null)}>{t("common.cancel")}</Button>
            <Button variant="destructive" onClick={async () => {
              const p = removing; setRemoving(null);
              try { await api("DELETE", `/providers/${p.id}?confirm=true`); load(); } catch (e) { toast({ tone: "err", text: (e as ApiError).body.title }); }
            }}>{t("providers.remove")}</Button>
          </div>
        </>)}
      </Sheet>
    </div>
  );
}

function ConnectSheet({ open, onClose, onConnected }: { open: boolean; onClose: () => void; onConnected: (p: ProviderInfo) => void }) {
  const t = useT();
  const { effective, items, reload } = useStore();
  const [key, setKey] = useState("");
  const [result, setResult] = useState<TestResult | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [enableAI, setEnableAI] = useState(true);
  useEffect(() => { if (!open) { setKey(""); setResult(null); setErr(null); } }, [open]);
  const looksOk = key.trim().length >= 20;

  async function testKey() {
    setBusy(true); setErr(null); setResult(null);
    try { setResult(await api<TestResult>("POST", "/providers/test-key", { kind: "openrouter", api_key: key.trim() })); }
    catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  }
  async function save() {
    setBusy(true);
    try {
      const p = await api<ProviderInfo>("POST", "/providers", { kind: "openrouter", api_key: key.trim() });
      setKey("");
      if (enableAI && !effective["ai_providers.enabled"] && items.find((i) => i.key === "ai_providers.enabled")) {
        await api("PATCH", "/settings", { scope: "system", set: { "ai_providers.enabled": true } }).catch(() => undefined);
        await reload();
      }
      onConnected(p);
    } catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  }

  return (
    <Sheet open={open} onClose={onClose} label={t("providers.connectOR")} width={520}>
      <div className="provider-hero__mark"><Icon name="sparkle" size={22} stroke={1.5} /></div>
      <h2 style={{ marginTop: 14 }}>{t("providers.connectOR")}</h2>
      <p>{t("providers.step1Body")}</p>
      <a className="linkrow" href={KEY_URL} target="_blank" rel="noreferrer noopener">
        <Icon name="link" size={15} /> {t("providers.openKeys")} <span className="mono muted">openrouter.ai/settings/keys</span>
      </a>
      <label className="field" style={{ marginTop: 16 }}>
        <span className="field__label">{t("providers.key")}</span>
        <input className="field__input mono" type="password" autoComplete="off" spellCheck={false} placeholder="sk-or-v1-…"
          value={key} onChange={(e) => { setKey(e.target.value); setResult(null); setErr(null); }} />
      </label>
      {err && <p className="provider-card__error"><Icon name="warn" size={13} /> <b>{err.body.title}</b> {err.body.resolution}</p>}
      {result && (
        <div className="testresult">
          <span className="testresult__ok"><Icon name="check" size={14} stroke={2.4} /> {t("providers.ok")} <span className="muted">{result.latency_ms} ms</span></span>
          <div className="provider-card__grid">
            <div><span>{t("providers.remaining")}</span><b>{result.key?.limit === null || result.key?.limit === undefined ? t("providers.unlimited") : `${money(result.key.limit_remaining)} / ${money(result.key.limit)}`}</b></div>
            <div><span>{t("providers.usage")}</span><b>{money(result.key?.usage)}</b></div>
            <div><span>{t("providers.models")}</span><b>{result.models_count.toLocaleString()}</b></div>
          </div>
          {!effective["ai_providers.enabled"] && (
            <label className="checkrow"><Switch label={t("providers.enableAI")} checked={enableAI} onChange={setEnableAI} /> {t("providers.enableAI")}</label>
          )}
        </div>
      )}
      <div className="sheet__actions">
        <Button onClick={onClose}>{t("common.cancel")}</Button>
        {!result
          ? <Button variant="prominent" disabled={!looksOk || busy} onClick={testKey}>{busy ? t("providers.testing") : t("providers.test")}</Button>
          : <Button variant="prominent" disabled={busy} onClick={save}>{t("providers.save")}</Button>}
      </div>
    </Sheet>
  );
}

function ModelPicker({ provider, onClose }: { provider: ProviderInfo; onClose: () => void }) {
  const t = useT();
  const { toast } = useStore();
  const [models, setModels] = useState<ModelInfo[] | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [q, setQ] = useState(""); const [free, setFree] = useState(false);
  const [sel, setSel] = useState(provider.default_model);
  useEffect(() => { api<{ items: ModelInfo[] }>("GET", `/providers/${provider.id}/models`).then((r) => setModels(r.items)).catch((e) => setErr(e)); }, [provider.id]);
  const shown = useMemo(() => {
    const ql = q.trim().toLowerCase();
    return (models ?? []).filter((m) => (!free || m.free) && (!ql || m.id.toLowerCase().includes(ql) || m.name.toLowerCase().includes(ql))).slice(0, 250);
  }, [models, q, free]);

  async function save() {
    try { await api("PATCH", `/providers/${provider.id}`, { default_model: sel }); toast({ text: t("settings.applied"), sub: sel }); onClose(); }
    catch (e) { toast({ tone: "err", text: (e as ApiError).body.title }); }
  }
  return (
    <Sheet open onClose={onClose} label={t("providers.step2")} width={640}>
      <h2>{t("providers.step2")}</h2>
      <p>{t("providers.step2Body")}</p>
      <div className="modelbar">
        <label className="searchfield" style={{ margin: 0, flex: 1 }}>
          <Icon name="search" size={15} />
          <input type="search" placeholder={t("providers.searchModels")} value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
        </label>
        <label className="checkrow"><Switch label={t("providers.freeOnly")} checked={free} onChange={setFree} /> {t("providers.freeOnly")}</label>
      </div>
      <div className="modellist" role="radiogroup">
        {err && <p className="provider-card__error"><b>{err.body.title}</b> {err.body.resolution}</p>}
        {!models && !err && <div className="center"><Spinner /></div>}
        {shown.map((m) => (
          <button key={m.id} role="radio" aria-checked={sel === m.id} className={`modelrow${sel === m.id ? " is-selected" : ""}`} onClick={() => setSel(m.id)}>
            <span className="modelrow__radio" />
            <span className="modelrow__name"><b>{m.name}</b><span className="mono">{m.id}</span></span>
            <span>{m.recommended && <Badge tone="accent">{t("providers.recommended")}</Badge>}</span>
            <span className="modelrow__ctx">{ctx(m.context_length)}</span>
            <span className="modelrow__price mono">{price(m, t("providers.free"))}</span>
          </button>
        ))}
      </div>
      <div className="sheet__actions">
        <Button onClick={onClose}>{t("providers.skip")}</Button>
        <Button variant="prominent" disabled={!sel} onClick={save}>{t("providers.done")}</Button>
      </div>
    </Sheet>
  );
}
