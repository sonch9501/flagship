import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, type Plan, type Schema, type SchemaSetting, type SettingItem } from "../../app/api";
import { useT } from "../../app/i18n";
import { useStore } from "../../app/store";
import { Glass } from "../../design-system/Glass";
import { Badge, Button, Segmented, Select, Sheet, Slider, Spinner, Switch } from "../../design-system/controls";
import { Icon } from "../../design-system/Icon";
import { ProvidersPanel } from "./Providers";
import { BackupsPanel } from "./Backups";
import { IndexPanel } from "./IndexPanel";

const CAT_ICON: Record<string, string> = {
  general: "gear", appearance: "display", display: "display", accessibility: "person", workspace: "book", editor: "doc",
  search: "search", ai_providers: "sliders", model_routing: "sliders", rag: "search", opencode: "sliders", agents: "person",
  api_mcp: "sliders", automation: "clock", notifications: "info", storage: "doc", backup: "download", security: "lock",
  privacy: "shield", network: "pulse", performance: "pulse", cli: "doc", diagnostics: "pulse", updates: "download", about: "info",
};
const MODES = ["essential", "professional", "expert"] as const;
const rank = (m: string) => MODES.indexOf(m as any);

type Pending = { key: string; scope: string; set?: Record<string, any>; unset?: string[]; plan: Plan };

export function SettingsCenter({ category, go }: { category?: string; go: (p: string) => void }) {
  const t = useT();
  const { me, items, effective, reload, toast } = useStore();
  const [schema, setSchema] = useState<Schema | null>(null);
  const [query, setQuery] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [importDoc, setImportDoc] = useState<{ doc: any; plan: Plan } | null>(null);
  const [showJson, setShowJson] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const mode = (effective["general.ui_mode"] ?? "essential") as (typeof MODES)[number];
  const isAdmin = me.role === "admin";

  useEffect(() => { api<Schema>("GET", "/settings/schema").then(setSchema).catch(() => undefined); }, [effective["general.language"]]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "f") { e.preventDefault(); searchRef.current?.focus(); } };
    window.addEventListener("keydown", onKey); return () => window.removeEventListener("keydown", onKey);
  }, []);

  const defs = useMemo(() => Object.fromEntries((schema?.settings ?? []).map((s) => [s.key, s])), [schema]);
  const visible = items.filter((i) => rank(i.mode) <= rank(mode));
  const cats = (schema?.categories ?? []).filter((c) => visible.some((i) => i.category === c.id));
  const current = category && cats.some((c) => c.id === category) ? category : cats[0]?.id;
  const q = query.trim().toLowerCase();
  const results = q ? visible.filter((i) => `${i.key} ${i.label} ${i.description}`.toLowerCase().includes(q)) : [];
  const rows = q ? results : visible.filter((i) => i.category === current);
  const hiddenCount = q ? 0 : items.filter((i) => i.category === current && rank(i.mode) > rank(mode)).length;

  const targetScope = (i: SettingItem) => (i.scopes.includes("user") ? "user" : i.scopes.includes("device") && !isAdmin ? "device" : "system");

  async function change(i: SettingItem, value: any, unset = false) {
    const scope = targetScope(i);
    const body = unset ? { scope, unset: [i.key] } : { scope, set: { [i.key]: value } };
    try {
      const plan = await api<Plan>("POST", "/settings/validate", body);
      if (!plan.valid) {
        const e = plan.errors[0];
        return toast({ tone: "err", text: e.code === "settings.locked_by_policy" ? t("common.locked") : (e.messages?.[0] ?? e.code) });
      }
      if (plan.requires_confirmation.length) return setPending({ key: i.key, ...body, plan });
      await apply(body, false);
    } catch (e) { toast({ tone: "err", text: (e as ApiError).body?.title ?? String(e), sub: (e as ApiError).body?.resolution }); }
  }

  async function apply(body: any, confirm: boolean) {
    const r = await api<any>("PATCH", "/settings", { ...body, confirm });
    await reload();
    if (!r.applied?.length) return;
    const sub = [r.restart_required && t("settings.restart"), r.reindex_required && t("settings.reindex")].filter(Boolean).join(" · ");
    toast({ tone: sub ? "warn" : "ok", text: t("settings.applied"), sub: sub || undefined });
  }

  async function exportSettings() {
    const doc = await api<any>("POST", "/settings/export", { scope: "user" });
    const url = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: "application/json" }));
    const a = document.createElement("a"); a.href = url; a.download = `flagship-settings-${new Date().toISOString().slice(0, 10)}.json`; a.click();
    URL.revokeObjectURL(url);
  }
  async function pickImport(file: File) {
    try {
      const doc = JSON.parse(await file.text());
      const plan = await api<Plan>("POST", "/settings/import", { scope: "user", document: doc, dry_run: true });
      setImportDoc({ doc, plan });
    } catch (e) { toast({ tone: "err", text: (e as ApiError).body?.title ?? "Invalid file" }); }
  }

  if (!schema) return <div className="center-fill"><Spinner /></div>;
  const catLabel = (id: string) => schema.categories.find((c) => c.id === id)?.label ?? id;

  return (
    <div className="settings">
      <aside className="settings__nav">
        <label className="searchfield">
          <Icon name="search" size={15} />
          <input ref={searchRef} type="search" placeholder={t("settings.search")} value={query} onChange={(e) => setQuery(e.target.value)} aria-label={t("settings.search")} />
          <kbd>⌘F</kbd>
        </label>
        <ul className="catlist">
          {cats.map((c) => (
            <li key={c.id}>
              <a href={`#/settings/${c.id}`} onClick={() => setQuery("")} className={`catitem${!q && c.id === current ? " is-active" : ""}`}>
                <span className={`caticon caticon--${c.id}`}><Icon name={CAT_ICON[c.id] ?? "gear"} size={14} stroke={1.9} /></span>
                {c.label}
              </a>
            </li>
          ))}
        </ul>
      </aside>

      <section className="settings__pane">
        <Glass radius={999} variant="clear" className="toolbar">
          <h1 className="toolbar__title">{q ? `“${query}”` : catLabel(current!)}</h1>
          <div className="toolbar__actions">
            <Segmented size="sm" label={t("settings.mode")} value={mode} onChange={(m) => change(items.find((i) => i.key === "general.ui_mode")!, m)}
              options={MODES.map((m) => ({ value: m, label: m[0].toUpperCase() + m.slice(1) }))} />
            <button className="iconbtn" title={t("settings.history")} aria-label={t("settings.history")} onClick={() => setHistoryOpen(true)}><Icon name="clock" size={16} /></button>
            <button className="iconbtn" title={t("settings.export")} aria-label={t("settings.export")} onClick={exportSettings}><Icon name="download" size={16} /></button>
            <button className="iconbtn" title={t("settings.import")} aria-label={t("settings.import")} onClick={() => fileRef.current?.click()}><Icon name="upload" size={16} /></button>
            {mode === "expert" && <button className={`iconbtn${showJson ? " is-on" : ""}`} title="JSON" aria-label="JSON" onClick={() => setShowJson(!showJson)}><span className="mono" style={{ fontSize: 11, fontWeight: 700 }}>{"{ }"}</span></button>}
            <input ref={fileRef} type="file" accept="application/json" hidden onChange={(e) => e.target.files?.[0] && pickImport(e.target.files[0])} />
          </div>
        </Glass>

        <div className="settings__content" key={(q ? "q" : current) + mode}>
          {q && !rows.length && <p className="muted center">{t("settings.noResults")}</p>}
          {!q && current === "ai_providers" && <ProvidersPanel />}
          {!q && current === "backup" && <BackupsPanel />}
          {!q && current === "search" && <IndexPanel />}
          {showJson && mode === "expert" && !q && (
            <pre className="jsonview mono">{JSON.stringify(Object.fromEntries(rows.map((r) => [r.key, r.value])), null, 2)}</pre>
          )}
          {!showJson && groupBy(rows, q ? (r) => r.category : () => "_").map(([cat, list]) => (
            <div key={cat} className="group-wrap">
              {q && <h3 className="group-title">{catLabel(cat)}</h3>}
              <div className="group">
                {list.map((i) => <Row key={i.key} item={i} def={defs[i.key]} mode={mode} target={targetScope(i)} onChange={change} highlight={q} />)}
              </div>
            </div>
          ))}
          {!q && hiddenCount > 0 && (
            <p className="hint-more"><Icon name="info" size={14} /> {t("settings.hiddenHint")} <span className="muted">（+{hiddenCount}）</span></p>
          )}
          {!q && rows.length === 0 && <p className="muted center">{t("settings.empty")}</p>}
        </div>
      </section>

      <Sheet open={!!pending} onClose={() => setPending(null)} label={t("settings.confirm.title")}>
        {pending && (<>
          <div className="sheet__icon sheet__icon--warn"><Icon name="warn" size={22} /></div>
          <h2>{t("settings.confirm.title")}</h2>
          <p>{t("settings.confirm.body")}</p>
          <DiffList plan={pending.plan} defs={defs} />
          <div className="sheet__actions">
            <Button variant="glass" onClick={() => setPending(null)}>{t("common.cancel")}</Button>
            <Button variant="destructive" onClick={async () => { const p = pending; setPending(null);
              await apply({ scope: p.scope, set: p.set, unset: p.unset }, true).catch((e) => toast({ tone: "err", text: (e as ApiError).body.title })); }}>
              {t("common.apply")}
            </Button>
          </div>
        </>)}
      </Sheet>

      <Sheet open={!!importDoc} onClose={() => setImportDoc(null)} label={t("settings.importReview")} width={540}>
        {importDoc && (<>
          <h2>{t("settings.importReview")}</h2>
          {importDoc.plan.diff.length ? <DiffList plan={importDoc.plan} defs={defs} /> : <p>{t("settings.noChanges")}</p>}
          <div className="sheet__actions">
            <Button variant="glass" onClick={() => setImportDoc(null)}>{t("common.cancel")}</Button>
            <Button variant="prominent" disabled={!importDoc.plan.valid || !importDoc.plan.diff.length} onClick={async () => {
              const d = importDoc; setImportDoc(null);
              try { await api("POST", "/settings/import", { scope: "user", document: d.doc, confirm: true }); await reload(); toast({ text: t("settings.applied") }); }
              catch (e) { toast({ tone: "err", text: (e as ApiError).body.title }); }
            }}>{t("common.apply")}</Button>
          </div>
        </>)}
      </Sheet>

      <HistorySheet open={historyOpen} onClose={() => setHistoryOpen(false)} defs={defs} go={go} />
    </div>
  );
}

function groupBy<T>(xs: T[], f: (x: T) => string): [string, T[]][] {
  const m = new Map<string, T[]>();
  xs.forEach((x) => { const k = f(x); m.set(k, [...(m.get(k) ?? []), x]); });
  return [...m.entries()];
}

function fmt(def: SchemaSetting | undefined, v: any): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "boolean") return document.documentElement.lang === "en" ? (v ? "On" : "Off") : (v ? "オン" : "オフ");
  const opts = (def as any)?.options;
  return opts?.[v] ?? String(v);
}

function DiffList({ plan, defs }: { plan: Plan; defs: Record<string, SchemaSetting> }) {
  const t = useT();
  return (
    <div className="diff">
      {plan.diff.filter((d) => !("lock" in d)).map((d) => (
        <div key={d.key} className="diff__row">
          <span className="diff__label">{defs[d.key]?.label ?? d.key}</span>
          <span className="diff__vals"><s>{fmt(defs[d.key], d.effective_before ?? d.old)}</s><Icon name="chevron" size={12} /><b>{d.unset ? t("common.default") : fmt(defs[d.key], d.new)}</b></span>
        </div>
      ))}
      {plan.impacts.map((i) => <p key={i} className="diff__impact"><Icon name="info" size={13} /> {t(`settings.${i}`)}</p>)}
    </div>
  );
}

function Row({ item, def, mode, target, onChange, highlight }:
  { item: SettingItem; def?: SchemaSetting; mode: string; target: string; onChange: (i: SettingItem, v: any, unset?: boolean) => void; highlight: string }) {
  const t = useT();
  const type = def?.type ?? {};
  const types: string[] = Array.isArray(type.type) ? type.type : [type.type];
  const disabled = !item.editable;
  const options: Record<string, string> = (def as any)?.options ?? {};
  const resettable = item.source === target && !item.locked_by;
  const showRec = item.recommended !== null && item.recommended !== undefined && item.value !== item.recommended && mode !== "expert";

  let control: React.ReactNode;
  if (item.secret) {
    control = <SecretControl item={item} onSave={(v) => onChange(item, v)} disabled={disabled} />;
  } else if (types.includes("boolean")) {
    control = <Switch label={item.label} checked={!!item.value} disabled={disabled} onChange={(v) => onChange(item, v)} />;
  } else if (type.enum) {
    const opts = type.enum.map((v: string) => ({ value: v, label: options[v] ?? v }));
    const short = opts.length <= 4 && opts.reduce((a: number, o: any) => a + o.label.length, 0) <= 26;
    control = short
      ? <Segmented size="sm" label={item.label} value={item.value} options={opts} disabled={disabled} onChange={(v) => onChange(item, v)} />
      : <Select label={item.label} value={item.value} options={opts} disabled={disabled} onChange={(v) => onChange(item, v)} />;
  } else if (types.includes("integer") || types.includes("number")) {
    const min = type.minimum ?? 0, max = type.maximum ?? 100;
    const float = types.includes("number") && !types.includes("integer");
    if ((max - min <= 100 || float) && type.maximum !== undefined) {
      control = <Slider label={item.label} value={Number(item.value ?? min)} min={min} max={max} step={float ? 0.05 : 1}
        suffix={item.key.endsWith("opacity") ? "%" : float ? "×" : ""} disabled={disabled} onCommit={(v) => onChange(item, v)} />;
    } else {
      control = <InlineInput type="number" value={item.value ?? ""} disabled={disabled} min={min} max={max}
        onCommit={(raw) => onChange(item, raw === "" && types.includes("null") ? null : float ? Number(raw) : parseInt(raw, 10))} />;
    }
  } else if (type.pattern === "^#[0-9A-Fa-f]{6}$") {
    control = <ColorControl value={item.value} disabled={disabled} onChange={(v) => onChange(item, v)} />;
  } else {
    control = <InlineInput type="text" value={item.value ?? ""} disabled={disabled} placeholder="—"
      onCommit={(raw) => onChange(item, raw === "" && types.includes("null") ? null : raw)} />;
  }

  const label = highlight ? mark(item.label, highlight) : item.label;
  return (
    <div className={`row${disabled ? " is-disabled" : ""}`} id={`setting-${item.key}`}>
      <div className="row__text">
        <div className="row__label">
          <span>{label}</span>
          {item.locked_by && <Badge icon="lock">{t("common.locked")}</Badge>}
          {item.effects.includes("restart") && mode !== "essential" && <Badge tone="warn">restart</Badge>}
          {item.effects.includes("reindex") && mode !== "essential" && <Badge tone="warn">reindex</Badge>}
        </div>
        <div className="row__desc">{item.description}</div>
        <div className="row__meta">
          {!item.is_default && <span className="srcchip">{t(`settings.source.${item.source}`)}</span>}
          {showRec && <span className="rec">{t("settings.recommendedValue", { v: fmt(def, item.recommended) })}</span>}
          {mode === "expert" && <code className="keychip mono">{item.key}</code>}
        </div>
      </div>
      <div className="row__control">
        {control}
        {resettable && !disabled && (
          <button className="iconbtn iconbtn--sm" title={t("common.reset")} aria-label={t("common.reset")} onClick={() => onChange(item, null, true)}>
            <Icon name="reset" size={14} />
          </button>
        )}
      </div>
    </div>
  );
}

function mark(text: string, q: string) {
  const i = text.toLowerCase().indexOf(q.toLowerCase());
  if (i < 0) return text;
  return <>{text.slice(0, i)}<mark>{text.slice(i, i + q.length)}</mark>{text.slice(i + q.length)}</>;
}

function InlineInput({ value, onCommit, ...rest }: { value: any; onCommit: (raw: string) => void } & Omit<React.InputHTMLAttributes<HTMLInputElement>, "value">) {
  const [v, setV] = useState(String(value ?? ""));
  useEffect(() => setV(String(value ?? "")), [value]);
  const commit = () => { if (v !== String(value ?? "")) onCommit(v); };
  return <input className="inline-input" value={v} onChange={(e) => setV(e.target.value)} onBlur={commit}
    onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") setV(String(value ?? "")); }} {...rest} />;
}

const SWATCHES = ["#0A84FF", "#5E5CE6", "#BF5AF2", "#FF375F", "#FF9F0A", "#FFD60A", "#30D158", "#8E8E93"];
function ColorControl({ value, onChange, disabled }: { value: string; onChange: (v: string) => void; disabled?: boolean }) {
  return (
    <div className="swatches" role="radiogroup">
      {SWATCHES.map((c) => (
        <button key={c} role="radio" aria-checked={c.toLowerCase() === value?.toLowerCase()} aria-label={c} disabled={disabled}
          className={`swatch${c.toLowerCase() === value?.toLowerCase() ? " is-selected" : ""}`} style={{ ["--c" as any]: c }} onClick={() => onChange(c)} />
      ))}
      <label className="swatch swatch--custom" title="Custom">
        <input type="color" value={value} disabled={disabled} onChange={(e) => onChange(e.target.value.toUpperCase())} />
      </label>
    </div>
  );
}

function SecretControl({ item, onSave, disabled }: { item: SettingItem; onSave: (v: string | null) => void; disabled?: boolean }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [v, setV] = useState("");
  return (<>
    <span className="secret-state">{item.value ? t("settings.secret.set") : t("settings.secret.unset")}</span>
    <Button size="sm" disabled={disabled} onClick={() => setOpen(true)}>{t("settings.secret.change")}</Button>
    <Sheet open={open} onClose={() => { setOpen(false); setV(""); }} label={item.label} width={420}>
      <h2>{item.label}</h2>
      <p>{item.description}</p>
      <input className="field__input" type="password" autoComplete="off" value={v} onChange={(e) => setV(e.target.value)} autoFocus />
      <div className="sheet__actions">
        <Button onClick={() => { setOpen(false); setV(""); }}>{t("common.cancel")}</Button>
        <Button variant="prominent" disabled={!v} onClick={() => { onSave(v); setV(""); setOpen(false); }}>{t("common.apply")}</Button>
      </div>
    </Sheet>
  </>);
}

function HistorySheet({ open, onClose, defs }: { open: boolean; onClose: () => void; defs: Record<string, SchemaSetting>; go: (p: string) => void }) {
  const t = useT();
  const { reload, toast } = useStore();
  const [items, setItems] = useState<any[] | null>(null);
  const load = () => api<any>("GET", "/settings/history?limit=60").then((r) => setItems(r.items));
  useEffect(() => { if (open) load(); }, [open]);
  async function undo(version: number) {
    try {
      const plan = await api<any>("POST", "/settings/rollback", { version, dry_run: true });
      const r = await api<any>("POST", "/settings/rollback", { version, confirm: plan.requires_confirmation?.length ? window.confirm(t("settings.confirm.title")) : false });
      await reload(); await load();
      toast({ text: t("settings.undone"), sub: r.skipped_secret_keys?.length ? t("settings.undoSecrets") : undefined });
    } catch (e) { toast({ tone: "err", text: (e as ApiError).body?.title ?? String(e), sub: (e as ApiError).body?.resolution }); }
  }
  return (
    <Sheet open={open} onClose={onClose} label={t("settings.history")} width={620}>
      <h2>{t("settings.history")}</h2>
      {!items ? <Spinner /> : (
        <ol className="history">
          {items.map((h) => (
            <li key={h.version}>
              <div className="history__head">
                <span className="mono">#{h.version}</span>
                <span>{new Date(h.at).toLocaleString()}</span>
                <Badge>{h.client.toUpperCase()}</Badge>
                <Badge tone="accent">{t(`settings.source.${h.scope}`)}</Badge>
                <span className="muted">{h.actor}</span>
                {h.kind !== "rollback" && h.changes.some((c: any) => !("lock" in c)) && (
                  <button className="btn btn--plain btn--sm history__undo" onClick={() => undo(h.version)}><Icon name="reset" size={12} /> {t("settings.undo")}</button>
                )}
              </div>
              <ul>{h.changes.filter((c: any) => !("lock" in c)).map((c: any) => (
                <li key={c.key}>{defs[c.key]?.label ?? c.key}: <s>{fmt(defs[c.key], c.effective_before ?? c.old)}</s> → <b>{c.unset ? t("common.default") : fmt(defs[c.key], c.new)}</b></li>
              ))}</ul>
            </li>
          ))}
        </ol>
      )}
      <div className="sheet__actions"><Button onClick={onClose}>{t("common.close")}</Button></div>
    </Sheet>
  );
}
