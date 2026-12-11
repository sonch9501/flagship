import { useState } from "react";
import type { ApiError } from "../app/api";
import { useT } from "../app/i18n";
import { Glass } from "../design-system/Glass";
import { Button } from "../design-system/controls";
import { Icon } from "../design-system/Icon";

/** What happened / why / how to fix / retry / technical details (Expert). */
export function ErrorPanel({ error, onRetry, showDetail = false }: { error: ApiError; onRetry?: () => void; showDetail?: boolean }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const b = error.body;
  return (
    <Glass radius={24} className="error-panel" role="alert">
      <div className="error-panel__icon"><Icon name="warn" size={22} /></div>
      <h2>{b.title}</h2>
      {b.cause && <p>{b.cause}</p>}
      {b.resolution && <p className="error-panel__fix"><Icon name="arrowUp" size={13} /> {b.resolution}</p>}
      <div className="error-panel__actions">
        {onRetry && <Button variant="prominent" onClick={onRetry}>{t("common.retry")}</Button>}
        {(showDetail || b.detail !== undefined) && <Button variant="plain" onClick={() => setOpen(!open)}>{t("common.details")}</Button>}
      </div>
      {open && <pre className="error-panel__detail mono">{JSON.stringify({ code: b.code, status: b.status, request_id: b.request_id, detail: b.detail }, null, 2)}</pre>}
    </Glass>
  );
}
