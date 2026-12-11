import { useEffect, useState } from "react";
import { api, type NoteSummary } from "../../app/api";
import { useT } from "../../app/i18n";
import { useStore } from "../../app/store";
import { Icon } from "../../design-system/Icon";
import { StatusDot } from "../../design-system/controls";
import { catLabel } from "../knowledge/Knowledge";

type Report = { overall: string; version: string; checks: { id: string; status: string; summary: string }[] };

export function Home({ go }: { go: (p: string) => void }) {
  const t = useT();
  const { me, effective, version } = useStore();
  const [diag, setDiag] = useState<Report | null>(null);
  const [recent, setRecent] = useState<{ total: number; items: NoteSummary[] } | null>(null);
  const [q, setQ] = useState("");
  useEffect(() => {
    api<Report>("POST", "/system/diagnostics").then(setDiag).catch(() => undefined);
    api<{ total: number; items: NoteSummary[] }>("GET", "/notes?limit=6").then(setRecent).catch(() => undefined);
  }, []);
  const counts = diag ? diag.checks.reduce<Record<string, number>>((a, c) => ({ ...a, [c.status]: (a[c.status] ?? 0) + 1 }), {}) : {};
  const en = effective["general.language"] === "en";
  const hour = new Date().getHours();
  const hello = en ? (hour < 11 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening")
    : (hour < 11 ? "おはようございます" : hour < 18 ? "こんにちは" : "こんばんは");

  return (
    <div className="page">
      <header className="hero-home">
        <p className="eyebrow">{hello}</p>
        <h1 className="display">{t("home.greeting", { name: me.username })}</h1>
      </header>

      <form className="homesearch" onSubmit={(e) => { e.preventDefault(); if (q.trim()) go(`knowledge/search/${encodeURIComponent(q.trim())}`); }}>
        <Icon name="search" size={20} />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("home.searchPh")} aria-label={t("home.searchPh")} />
        <kbd>↵</kbd>
      </form>

      <section className="home-section">
        <div className="home-section__head">
          <h2>{t("home.recent")}</h2>
          {!!recent?.total && <button className="btn btn--plain btn--sm" onClick={() => go("knowledge")}>{t("home.seeAll")} <Icon name="chevron" size={12} /></button>}
        </div>
        {recent && !recent.items.length ? (
          <button className="recent-empty" onClick={() => go("knowledge")}>
            <Icon name="compose" size={18} /> {t("home.noNotes")} — {t("knowledge.new")}
          </button>
        ) : (
          <div className="recent">
            {recent?.items.map((n) => (
              <button key={n.id} className="recent__card" onClick={() => go(`knowledge/note/${n.id}`)}>
                <span className="recent__cat">{n.kind === "document" ? <Icon name="doc" size={12} /> : <Icon name="folder" size={12} />}{catLabel(t, n.category)}</span>
                <strong>{n.title || t("knowledge.untitled")}</strong>
                <span className="recent__excerpt">{n.excerpt}</span>
                <span className="recent__date">{new Date(n.updated_at).toLocaleDateString()}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      <div className="tiles">
        <button className="tile" onClick={() => go("diagnostics")}>
          <div className="tile__head"><Icon name="pulse" /><span>{t("home.status")}</span><Icon name="chevron" size={14} className="tile__go" /></div>
          {diag ? (<>
            <div className="tile__big"><StatusDot status={diag.overall} /> {t(`status.${diag.overall}`)}</div>
            <div className="tile__meta">
              {(["ok", "warning", "error", "unconfigured"] as const).map((s) => counts[s] ? <span key={s}><StatusDot status={s} /> {t(`status.${s}`)} {counts[s]}</span> : null)}
            </div>
          </>) : <div className="tile__big tile__big--muted">—</div>}
        </button>
        <button className="tile" onClick={() => go("settings/ai_providers")}>
          <div className="tile__head"><Icon name="sparkle" /><span>{t("providers.title")}</span><Icon name="chevron" size={14} className="tile__go" /></div>
          <ProvidersTile />
        </button>
        <button className="tile" onClick={() => go("settings")}>
          <div className="tile__head"><Icon name="sliders" /><span>{t("home.settings")}</span><Icon name="chevron" size={14} className="tile__go" /></div>
          <div className="tile__big">{String(effective["general.ui_mode"] ?? "essential").replace(/^./, (c) => c.toUpperCase())}</div>
          <div className="tile__meta"><span>rev. {version}</span><span>FLAGSHIP {diag?.version ?? ""}</span></div>
        </button>
      </div>
    </div>
  );
}

function ProvidersTile() {
  const t = useT();
  const [items, setItems] = useState<any[] | null>(null);
  useEffect(() => { api<{ items: any[] }>("GET", "/providers").then((r) => setItems(r.items)).catch(() => setItems([])); }, []);
  if (!items) return <div className="tile__big tile__big--muted">—</div>;
  if (!items.length) return (<><div className="tile__big tile__big--muted">{t("status.unconfigured")}</div><div className="tile__meta"><span>{t("providers.connectOR")}</span></div></>);
  const p = items[0];
  return (<>
    <div className="tile__big"><StatusDot status={p.last_test_ok === false ? "error" : "ok"} /> {p.name}</div>
    <div className="tile__meta"><span className="mono">{p.default_model || "—"}</span></div>
  </>);
}
