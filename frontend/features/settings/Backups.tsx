import { useCallback, useEffect, useRef, useState } from "react";
import { api, apiUpload, ApiError } from "../../app/api";
import { useT } from "../../app/i18n";
import { useStore } from "../../app/store";
import { Badge, Button, Sheet, Spinner, Switch } from "../../design-system/controls";
import { Icon } from "../../design-system/Icon";

type Backup = { id: string; created_at: string | null; kind: string; size: number; counts?: Record<string, number>;
  includes_secrets?: boolean; invalid?: boolean; app_version?: string };
type List = { items: Backup[]; schedule: { enabled: boolean; frequency: string; retention_days: number; last_auto: string | null; next_due: string | null }; location: string };

const size = (n: number) => (n < 1024 ? `${n} B` : n < 1 << 20 ? `${(n / 1024).toFixed(0)} KB` : `${(n / (1 << 20)).toFixed(1)} MB`);

export function BackupsPanel() {
  const t = useT();
  const { me, toast } = useStore();
  const [data, setData] = useState<List | null>(null);
  const [busy, setBusy] = useState(false);
  const [keys, setKeys] = useState(true);
  const [restoreTarget, setRestoreTarget] = useState<Backup | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Backup | null>(null);
  const [restoring, setRestoring] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const load = useCallback(() => api<List>("GET", "/backups").then(setData), []);
  useEffect(() => { if (me.role === "admin") load().catch(() => setData(null)); }, [load, me.role]);

  const exportBtn = (
    <div className="backup-export">
      <div><strong>{t("backup.export")}</strong><span>{t("backup.exportHint")}</span></div>
      <a className="btn btn--glass-solid btn--sm" href="/api/v1/export/knowledge" download><Icon name="download" size={14} /> ZIP</a>
    </div>
  );
  if (me.role !== "admin") return <div className="providers">{exportBtn}</div>;
  if (!data) return <div className="center"><Spinner /></div>;

  async function createNow() {
    setBusy(true);
    try { const b = await api<Backup>("POST", "/backups", { include_secrets: keys }); toast({ text: t("backup.created"), sub: size(b.size) }); await load(); }
    catch (e) { toast({ tone: "err", text: (e as ApiError).body.title, sub: (e as ApiError).body.resolution }); }
    finally { setBusy(false); }
  }
  async function upload(f: File) {
    try {
      const fd = new FormData(); fd.append("file", f);
      const b = await apiUpload<Backup>("/backups/upload", fd);
      toast({ text: t("backup.uploaded") }); await load(); setRestoreTarget(b);
    } catch (e) { toast({ tone: "err", text: (e as ApiError).body.title, sub: (e as ApiError).body.resolution }); }
  }
  async function doRestore(b: Backup) {
    setRestoring(true);
    try {
      await api("POST", `/backups/${encodeURIComponent(b.id)}/restore`, { confirm: true });
      toast({ text: t("backup.restored") });
      setTimeout(() => location.reload(), 1200);
    } catch (e) { setRestoring(false); setRestoreTarget(null); toast({ tone: "err", text: (e as ApiError).body.title, sub: (e as ApiError).body.resolution }); }
  }
  const s = data.schedule;
  const fmt = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : "—");

  return (
    <div className="providers">
      <div className="backup-hero">
        <div className="provider-hero__mark backup-mark"><Icon name="download" size={20} stroke={1.6} /></div>
        <div className="provider-hero__text">
          <strong>{t("backup.auto")}: {s.enabled ? `${t(`backup.${s.frequency}`)} · ${t("backup.days", { n: String(s.retention_days) })}` : t("backup.autoOff")}</strong>
          <span>{t("backup.last")} {fmt(s.last_auto)}{s.next_due && ` · ${t("backup.next")} ${fmt(s.next_due)}`}</span>
          <span className="mono muted backup-loc">{t("backup.location")}: {data.location}</span>
        </div>
        <div className="backup-actions">
          <Button variant="prominent" onClick={createNow} disabled={busy}>{busy ? t("backup.running") : t("backup.now")}</Button>
          <label className="checkrow backup-keys" title={t("backup.includeKeysHint")}>
            <Switch label={t("backup.includeKeys")} checked={keys} onChange={setKeys} /> {t("backup.includeKeys")}
          </label>
        </div>
      </div>

      <div className="group">
        {!data.items.length && <p className="muted center">{t("backup.empty")}</p>}
        {data.items.map((b) => (
          <div key={b.id} className="row">
            <div className="row__text">
              <div className="row__label">
                <span>{b.created_at ? new Date(b.created_at).toLocaleString() : b.id}</span>
                {b.invalid ? <Badge tone="err">{t("backup.invalid")}</Badge> : <Badge tone={b.kind === "auto" ? "accent" : "neutral"}>{t(`backup.kind.${b.kind}`)}</Badge>}
                {b.includes_secrets && <Badge icon="lock">{t("backup.withKeys")}</Badge>}
              </div>
              <div className="row__desc">{size(b.size)}{b.counts && ` · ${t("backup.notes", { n: String(b.counts.notes ?? 0) })}`}{b.app_version && ` · v${b.app_version}`}</div>
              <div className="row__meta"><code className="keychip mono">{b.id}</code></div>
            </div>
            <div className="row__control">
              <a className="iconbtn" href={`/api/v1/backups/${encodeURIComponent(b.id)}/download`} title={t("backup.download")} aria-label={t("backup.download")}><Icon name="download" size={16} /></a>
              {!b.invalid && <Button size="sm" onClick={() => setRestoreTarget(b)}>{t("backup.restore")}</Button>}
              <button className="iconbtn" title={t("backup.delete")} aria-label={t("backup.delete")} onClick={() => setDeleteTarget(b)}><Icon name="trash" size={16} /></button>
            </div>
          </div>
        ))}
      </div>
      <div className="backup-foot">
        <Button size="sm" icon="upload" onClick={() => fileRef.current?.click()}>{t("backup.upload")}</Button>
        <input ref={fileRef} type="file" accept=".zip,application/zip" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} />
      </div>
      {exportBtn}

      <Sheet open={!!restoreTarget} onClose={() => !restoring && setRestoreTarget(null)} label={t("backup.restoreTitle")} width={480}>
        {restoreTarget && (<>
          <div className="sheet__icon sheet__icon--warn"><Icon name="warn" size={22} /></div>
          <h2>{t("backup.restoreTitle")}</h2>
          <p>{t("backup.restoreBody")}</p>
          <div className="diff"><div className="diff__row"><span className="diff__label">{restoreTarget.created_at ? new Date(restoreTarget.created_at).toLocaleString() : restoreTarget.id}</span>
            <span className="diff__vals">{size(restoreTarget.size)}{restoreTarget.counts && ` · ${t("backup.notes", { n: String(restoreTarget.counts.notes ?? 0) })}`}</span></div></div>
          <div className="sheet__actions">
            <Button onClick={() => setRestoreTarget(null)} disabled={restoring}>{t("common.cancel")}</Button>
            <Button variant="destructive" onClick={() => doRestore(restoreTarget)} disabled={restoring}>{restoring ? t("backup.restoring") : t("backup.restore")}</Button>
          </div>
        </>)}
      </Sheet>
      <Sheet open={!!deleteTarget} onClose={() => setDeleteTarget(null)} label={t("backup.deleteTitle")} width={420}>
        {deleteTarget && (<>
          <h2>{t("backup.deleteTitle")}</h2><p>{t("backup.deleteBody")}</p>
          <div className="sheet__actions">
            <Button onClick={() => setDeleteTarget(null)}>{t("common.cancel")}</Button>
            <Button variant="destructive" onClick={async () => { const b = deleteTarget; setDeleteTarget(null); await api("DELETE", `/backups/${encodeURIComponent(b.id)}?confirm=true`); load(); }}>{t("backup.delete")}</Button>
          </div>
        </>)}
      </Sheet>
    </div>
  );
}
