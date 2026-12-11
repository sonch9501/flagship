import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, apiUpload, ApiError, type NoteFull, type NoteSummary, type SearchHit } from "../../app/api";
import { useT } from "../../app/i18n";
import { useStore } from "../../app/store";
import { Glass } from "../../design-system/Glass";
import { Button, Segmented, Sheet, Spinner } from "../../design-system/controls";
import { Icon } from "../../design-system/Icon";
import { Highlight, Markdown } from "../../components/Markdown";

type Cat = { name: string; count: number };
type SaveState = "saved" | "saving" | "unsaved";

export const catLabel = (t: (k: string) => string, c: string) => (c === "inbox" ? t("cat.inbox") : c);

function relTime(iso: string, lang: string) {
  const d = new Date(iso), now = new Date();
  const diff = (now.getTime() - d.getTime()) / 1000;
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  if (diff < 60) return rtf.format(0, "minute");
  if (diff < 3600) return rtf.format(-Math.round(diff / 60), "minute");
  if (diff < 86400 && d.getDate() === now.getDate()) return d.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
  if (diff < 7 * 86400) return d.toLocaleDateString(lang, { weekday: "short" });
  return d.toLocaleDateString(lang, { year: d.getFullYear() === now.getFullYear() ? undefined : "numeric", month: "short", day: "numeric" });
}

export function Knowledge({ route }: { route: string[] }) {
  const t = useT();
  const { effective, toast } = useStore();
  const lang = effective["general.language"] ?? "ja";
  const [cats, setCats] = useState<Cat[]>([]);
  const [trashCount, setTrashCount] = useState(0);
  const [filter, setFilter] = useState<string>("__all");
  const [items, setItems] = useState<NoteSummary[] | null>(null);
  const [query, setQuery] = useState(route[1] === "search" ? decodeURIComponent(route[2] ?? "") : "");
  const [hits, setHits] = useState<{ total: number; items: SearchHit[] } | null>(null);
  const [selected, setSelected] = useState<number | null>(route[1] === "note" ? Number(route[2]) : null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(0);
  const fileRef = useRef<HTMLInputElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const trash = filter === "__trash";

  const refresh = useCallback(async () => {
    const [c, n] = await Promise.all([
      api<{ items: Cat[]; trash: number }>("GET", "/categories"),
      api<{ items: NoteSummary[] }>("GET", `/notes?limit=200${trash ? "&trash=true" : ""}${filter !== "__all" && !trash ? `&category=${encodeURIComponent(filter)}` : ""}`),
    ]);
    setCats(c.items); setTrashCount(c.trash); setItems(n.items);
  }, [filter, trash]);
  useEffect(() => { refresh().catch(() => setItems([])); }, [refresh]);

  useEffect(() => {
    const q = query.trim();
    if (!q) { setHits(null); return; }
    const h = setTimeout(() => {
      const cat = filter !== "__all" && !trash ? `&category=${encodeURIComponent(filter)}` : "";
      api<{ total: number; items: SearchHit[] }>("GET", `/search?q=${encodeURIComponent(q)}&limit=100${cat}`).then(setHits).catch(() => undefined);
    }, 160);
    return () => clearTimeout(h);
  }, [query, filter, trash]);

  const create = useCallback(async () => {
    const cat = filter !== "__all" && !trash ? filter : undefined;
    const n = await api<NoteFull>("POST", "/notes", { title: "", body: "", category: cat });
    setQuery(""); await refresh(); setSelected(n.id);
    requestAnimationFrame(() => document.querySelector<HTMLInputElement>(".editor__title")?.focus());
  }, [filter, trash, refresh]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey)) return;
      const k = e.key.toLowerCase();
      if (k === "n") { e.preventDefault(); create(); }
      if (k === "k" || (k === "f" && !(document.activeElement instanceof HTMLTextAreaElement))) { e.preventDefault(); searchRef.current?.focus(); }
    };
    window.addEventListener("keydown", onKey); return () => window.removeEventListener("keydown", onKey);
  }, [create]);

  async function importFiles(files: FileList | File[]) {
    const list = Array.from(files);
    let lastId: number | null = null;
    for (const f of list) {
      setBusy((b) => b + 1);
      try {
        const fd = new FormData(); fd.append("file", f);
        if (filter !== "__all" && !trash) fd.append("category", filter);
        const n = await apiUpload<NoteFull>("/documents/import", fd);
        lastId = n.id;
        toast({ text: t("knowledge.imported", { name: f.name }), sub: `${n.chars.toLocaleString()} chars` });
      } catch (e) { toast({ tone: "err", text: `${f.name}: ${(e as ApiError).body.title}`, sub: (e as ApiError).body.resolution }); }
      finally { setBusy((b) => b - 1); }
    }
    await refresh();
    if (lastId) setSelected(lastId);
  }

  const onDrop = (e: React.DragEvent) => { e.preventDefault(); setDragging(false); if (e.dataTransfer.files.length) importFiles(e.dataTransfer.files); };
  const filterOptions = useMemo(() => [
    { value: "__all", label: t("knowledge.all") },
    ...cats.map((c) => ({ value: c.name, label: `${catLabel(t, c.name)}` })),
  ], [cats, t]);

  const listEmpty = items && !items.length && !hits;
  return (
    <div className="knowledge" onDragOver={(e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); setDragging(true); } }}
      onDragLeave={(e) => { if (e.currentTarget === e.target) setDragging(false); }} onDrop={onDrop}>
      <section className="klist">
        <div className="klist__head">
          <label className="searchfield">
            <Icon name="search" size={15} />
            <input ref={searchRef} type="search" placeholder={t("knowledge.searchPh")} value={query} onChange={(e) => setQuery(e.target.value)} />
            <kbd>⌘K</kbd>
          </label>
          <button className="iconbtn" title={t("knowledge.import")} aria-label={t("knowledge.import")} onClick={() => fileRef.current?.click()}>
            {busy ? <Spinner /> : <Icon name="upload" size={16} />}
          </button>
          <button className="iconbtn iconbtn--accent" title={`${t("knowledge.new")} (⌘N)`} aria-label={t("knowledge.new")} onClick={create}><Icon name="compose" size={17} /></button>
          <input ref={fileRef} type="file" multiple hidden accept=".md,.markdown,.txt,.log,.csv,.json,.yaml,.yml,.pdf,.docx,.html,.htm"
            onChange={(e) => { if (e.target.files) importFiles(e.target.files); e.target.value = ""; }} />
        </div>
        <div className="chips" role="tablist">
          {filterOptions.map((o) => (
            <button key={o.value} role="tab" aria-selected={filter === o.value} className={`chip${filter === o.value ? " is-active" : ""}`} onClick={() => setFilter(o.value)}>
              {o.label}{o.value !== "__all" && <span>{cats.find((c) => c.name === o.value)?.count}</span>}
            </button>
          ))}
          {trashCount > 0 && <button className={`chip chip--trash${trash ? " is-active" : ""}`} onClick={() => setFilter("__trash")}><Icon name="trash" size={12} />{t("knowledge.trash")}<span>{trashCount}</span></button>}
        </div>
        <div className="klist__items">
          {hits && <p className="klist__count">{t("knowledge.results", { n: String(hits.total) })}</p>}
          {hits && !hits.items.length && <p className="muted center">{t("knowledge.noResults")}</p>}
          {hits?.items.map((h) => (
            <button key={h.id} className={`kitem${selected === h.id ? " is-active" : ""}`} onClick={() => setSelected(h.id)}>
              <span className="kitem__title">{h.kind === "document" && <Icon name="doc" size={13} />}<span className="kitem__t"><Highlight text={h.title_highlight || t("knowledge.untitled")} /></span></span>
              <span className="kitem__excerpt"><Highlight text={h.snippet} /></span>
              <span className="kitem__meta">{(h as any).match === "semantic" && <span className="semantic-badge"><Icon name="sparkle" size={10} /> {t("search.semanticMatch")}</span>}{catLabel(t, h.category)} · {relTime(h.updated_at, lang)}</span>
            </button>
          ))}
          {!hits && items === null && <div className="center"><Spinner /></div>}
          {!hits && items?.map((n) => (
            <button key={n.id} className={`kitem${selected === n.id ? " is-active" : ""}`} onClick={() => setSelected(n.id)}>
              <span className="kitem__title">{n.kind === "document" && <Icon name="doc" size={13} />}<span className="kitem__t">{n.title || t("knowledge.untitled")}</span></span>
              <span className="kitem__excerpt">{n.excerpt || "—"}</span>
              <span className="kitem__meta">{relTime(n.updated_at, lang)}{filter === "__all" && ` · ${catLabel(t, n.category)}`}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="kpane">
        {selected ? (
          <Editor key={selected} id={selected} cats={cats}
            onChanged={refresh} onGone={() => { setSelected(null); refresh(); }} />
        ) : (
          <div className={`kempty${listEmpty ? " kempty--first" : ""}`}>
            <Icon name="book" size={40} stroke={1.2} />
            <h2>{listEmpty ? t("knowledge.emptyTitle") : t("knowledge.select")}</h2>
            {listEmpty && <p>{t("knowledge.emptyBody")}</p>}
            <div className="kempty__actions">
              <Button variant="prominent" icon="compose" onClick={create}>{t("knowledge.new")}</Button>
              <Button icon="upload" onClick={() => fileRef.current?.click()}>{t("knowledge.import")}</Button>
            </div>
          </div>
        )}
      </section>

      {dragging && (
        <div className="dropzone" onDragLeave={() => setDragging(false)}>
          <Glass radius={32} className="dropzone__card">
            <Icon name="upload" size={34} stroke={1.4} />
            <strong>{t("knowledge.drop")}</strong>
            <span>{t("knowledge.dropSub")}</span>
          </Glass>
        </div>
      )}
    </div>
  );
}

function Editor({ id, cats, onChanged, onGone }: { id: number; cats: Cat[]; onChanged: () => void; onGone: () => void }) {
  const t = useT();
  const { effective, toast } = useStore();
  const [note, setNote] = useState<NoteFull | null>(null);
  const [title, setTitle] = useState(""); const [body, setBody] = useState("");
  const [category, setCategory] = useState("inbox"); const [tags, setTags] = useState<string[]>([]);
  const [tagDraft, setTagDraft] = useState("");
  const [mode, setMode] = useState<"edit" | "preview">("edit");
  const [save, setSave] = useState<SaveState>("saved");
  const [purgeOpen, setPurgeOpen] = useState(false);
  const base = useRef<string>("");
  const dirty = useRef(false);
  const autosave = effective["editor.autosave"] !== false;
  const interval = Math.min(Number(effective["editor.autosave_interval_sec"] ?? 15), 15) * 1000;

  const load = useCallback(async () => {
    const n = await api<NoteFull>("GET", `/notes/${id}`);
    setNote(n); setTitle(n.title); setBody(n.body); setCategory(n.category); setTags(n.tags);
    base.current = n.updated_at; dirty.current = false; setSave("saved");
    setMode(n.kind === "document" ? "preview" : "edit");
  }, [id]);
  useEffect(() => { load().catch(() => onGone()); }, [load, onGone]);

  const persist = useCallback(async (patch?: Partial<NoteFull>) => {
    if (!note || note.deleted_at) return;
    setSave("saving");
    try {
      const n = await api<NoteFull>("PATCH", `/notes/${id}`, { title, body, category, tags, ...patch, base_updated_at: base.current });
      base.current = n.updated_at; dirty.current = false; setSave("saved"); onChanged();
    } catch (e) {
      const err = e as ApiError;
      if (err.body?.code === "note.conflict") { toast({ tone: "warn", text: t("knowledge.conflict") }); await load(); }
      else { setSave("unsaved"); toast({ tone: "err", text: err.body?.title ?? "Error", sub: err.body?.resolution }); }
    }
  }, [note, id, title, body, category, tags, onChanged, load, toast, t]);

  // Autosave: shortly after typing stops, and on the configured interval while typing continues.
  useEffect(() => {
    if (!dirty.current || !autosave) return;
    const idle = setTimeout(() => persist(), 1200);
    return () => clearTimeout(idle);
  }, [title, body, autosave, persist]);
  useEffect(() => {
    if (!autosave) return;
    const h = setInterval(() => { if (dirty.current) persist(); }, interval);
    return () => clearInterval(h);
  }, [autosave, interval, persist]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") { e.preventDefault(); persist(); } };
    const onLeave = (e: BeforeUnloadEvent) => { if (dirty.current) { e.preventDefault(); } };
    window.addEventListener("keydown", onKey); window.addEventListener("beforeunload", onLeave);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("beforeunload", onLeave); if (dirty.current) persist(); };
  }, [persist]);

  const edit = (f: () => void) => { f(); dirty.current = true; setSave("unsaved"); };

  if (!note) return <div className="center-fill"><Spinner /></div>;
  const inTrash = !!note.deleted_at;
  const allCats = Array.from(new Set(["inbox", ...cats.map((c) => c.name), category]));

  return (
    <div className="editor">
      <Glass radius={999} variant="clear" className="editor__bar">
        <label className="pill-select">
          <Icon name="folder" size={14} />
          <select value={category} disabled={inTrash} aria-label={t("knowledge.category")} onChange={(e) => {
            let v = e.target.value;
            if (v === "__new") { const name = prompt(t("knowledge.newCategoryPrompt"))?.trim(); if (!name) return; v = name; }
            setCategory(v); persist({ category: v });
          }}>
            {allCats.map((c) => <option key={c} value={c}>{catLabel(t, c)}</option>)}
            <option value="__new">{t("knowledge.newCategory")}</option>
          </select>
        </label>
        <div className="tags">
          {tags.map((tg) => (
            <span key={tg} className="tag">#{tg}{!inTrash && <button aria-label="remove" onClick={() => { const nt = tags.filter((x) => x !== tg); setTags(nt); persist({ tags: nt }); }}><Icon name="x" size={10} stroke={2.4} /></button>}</span>
          ))}
          {!inTrash && <input className="tag-input" value={tagDraft} placeholder={tags.length ? "" : t("knowledge.tagsPh")} aria-label={t("knowledge.tags")}
            onChange={(e) => setTagDraft(e.target.value)}
            onKeyDown={(e) => {
              if ((e.key === "Enter" || e.key === ",") && tagDraft.trim()) { e.preventDefault(); const nt = Array.from(new Set([...tags, tagDraft.trim().replace(/^#/, "")])); setTags(nt); setTagDraft(""); persist({ tags: nt }); }
              if (e.key === "Backspace" && !tagDraft && tags.length) { const nt = tags.slice(0, -1); setTags(nt); persist({ tags: nt }); }
            }} />}
        </div>
        <div className="editor__actions">
          <span className={`savestate savestate--${save}`}>{t(`knowledge.${save}`)}</span>
          {!inTrash && <Segmented size="sm" label="mode" value={mode} onChange={setMode}
            options={[{ value: "edit", label: t("knowledge.edit") }, { value: "preview", label: t("knowledge.preview") }]} />}
          {note.has_file && <a className="iconbtn" href={`/api/v1/notes/${note.id}/file`} title={t("knowledge.download")} aria-label={t("knowledge.download")}><Icon name="download" size={16} /></a>}
          {inTrash ? (<>
            <Button size="sm" onClick={async () => { await api("POST", `/notes/${note.id}/restore`); toast({ text: t("knowledge.restored") }); onChanged(); load(); }}>{t("knowledge.restore")}</Button>
            <Button size="sm" variant="destructive" onClick={() => setPurgeOpen(true)}>{t("knowledge.purge")}</Button>
          </>) : (
            <button className="iconbtn" title={t("knowledge.delete")} aria-label={t("knowledge.delete")} onClick={async () => {
              if (dirty.current) await persist();
              await api("DELETE", `/notes/${note.id}`); toast({ text: t("knowledge.moved") }); onGone();
            }}><Icon name="trash" size={16} /></button>
          )}
        </div>
      </Glass>

      <div className="editor__sheet">
        {note.kind === "document" && <p className="editor__source"><Icon name="doc" size={13} /> {note.source_name} · {(note.source_size / 1024).toFixed(0)} KB</p>}
        <input className="editor__title" value={title} placeholder={t("knowledge.titlePh")} readOnly={inTrash}
          onChange={(e) => edit(() => setTitle(e.target.value))} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); document.querySelector<HTMLTextAreaElement>(".editor__body")?.focus(); } }} />
        <p className="editor__meta">{new Date(note.updated_at).toLocaleString()} · {note.owner} · {body.length.toLocaleString()} chars</p>
        {mode === "edit" && !inTrash
          ? <AutoTextarea value={body} placeholder={t("knowledge.bodyPh")} onChange={(v) => edit(() => setBody(v))} />
          : <Markdown text={body || ""} />}
      </div>

      <Sheet open={purgeOpen} onClose={() => setPurgeOpen(false)} label={t("knowledge.purgeConfirm")} width={420}>
        <div className="sheet__icon sheet__icon--warn"><Icon name="warn" size={22} /></div>
        <h2>{t("knowledge.purgeConfirm")}</h2><p>{t("knowledge.purgeBody")}</p>
        <div className="sheet__actions">
          <Button onClick={() => setPurgeOpen(false)}>{t("common.cancel")}</Button>
          <Button variant="destructive" onClick={async () => { setPurgeOpen(false); await api("DELETE", `/notes/${note.id}?permanent=true&confirm=true`); onGone(); }}>{t("knowledge.purge")}</Button>
        </div>
      </Sheet>
    </div>
  );
}

function AutoTextarea({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { const el = ref.current; if (el) { el.style.height = "0px"; el.style.height = el.scrollHeight + "px"; } }, [value]);
  return <textarea ref={ref} className="editor__body" value={value} placeholder={placeholder} spellCheck={false}
    onChange={(e) => onChange(e.target.value)}
    onKeyDown={(e) => {
      if (e.key === "Tab") { e.preventDefault(); const el = e.currentTarget; const s = el.selectionStart; const v = el.value; onChange(v.slice(0, s) + "  " + v.slice(el.selectionEnd)); requestAnimationFrame(() => { el.selectionStart = el.selectionEnd = s + 2; }); }
    }} />;
}
