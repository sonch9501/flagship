import { useState } from "react";
import { api, ApiError } from "../../app/api";
import { useT } from "../../app/i18n";
import { Glass } from "../../design-system/Glass";
import { Button, TextField } from "../../design-system/controls";

export function Login({ onDone }: { onDone: () => void }) {
  const t = useT();
  const [u, setU] = useState(""); const [p, setP] = useState("");
  const [err, setErr] = useState<ApiError | null>(null); const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr(null);
    try { await api("POST", "/auth/login", { username: u, password: p, token_name: "browser", session_cookie: true }); setP(""); onDone(); }
    catch (x) { setErr(x as ApiError); } finally { setBusy(false); }
  }
  return (
    <div className="onboard">
      <Glass as="form" radius={32} className="wizard wizard--login" onSubmit={submit}>
        <span className="wordmark wordmark--lg">FLAGSHIP</span>
        <h2>{t("login.title")}</h2>
        <div className="form">
          <TextField label={t("setup.account.username")} value={u} autoComplete="username" autoFocus onChange={(e) => setU(e.target.value)} />
          <TextField label={t("setup.account.password")} type="password" value={p} autoComplete="current-password" onChange={(e) => setP(e.target.value)} />
        </div>
        {err && <p className="inline-error" role="alert"><strong>{err.body.title}</strong> {err.body.resolution}</p>}
        <Button variant="prominent" size="lg" type="submit" disabled={busy || !u || !p}>{t("login.submit")}</Button>
      </Glass>
    </div>
  );
}
