import { useMemo, useState } from "react";
import { api, ApiError } from "../../app/api";
import { useT } from "../../app/i18n";
import { Glass } from "../../design-system/Glass";
import { Button, Segmented, TextField } from "../../design-system/controls";
import { Icon } from "../../design-system/Icon";
import { ErrorPanel } from "../../components/ErrorPanel";

const STEPS = ["welcome", "purpose", "mode", "account", "ai", "privacy", "review", "done"] as const;
type Step = (typeof STEPS)[number];

function codeFromFragment(): string {
  // The Mac launcher opens  http://127.0.0.1:8790/#setup=XXXXXXXX  so people never have to type the code.
  const m = location.hash.match(/setup=([A-Za-z0-9]{8})/);
  if (m) history.replaceState(null, "", location.pathname);
  return m ? m[1].toUpperCase() : "";
}

export function Setup({ onDone }: { onDone: () => void }) {
  const t = useT();
  const prefilled = useMemo(codeFromFragment, []);
  const [step, setStep] = useState<Step>("welcome");
  const [purpose, setPurpose] = useState("engineering");
  const [mode, setMode] = useState<"essential" | "professional" | "expert">("essential");
  const [code, setCode] = useState(prefilled);
  const [username, setUsername] = useState("admin");
  const [pw, setPw] = useState(""); const [pw2, setPw2] = useState("");
  const [ai, setAi] = useState(false);
  const [sending, setSending] = useState<"disabled" | "ask" | "allowed">("ask");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const idx = STEPS.indexOf(step);
  const next = () => setStep(STEPS[Math.min(idx + 1, STEPS.length - 1)]);
  const back = () => setStep(STEPS[Math.max(idx - 1, 0)]);

  const accountOk = code.trim().length === 8 && username.length >= 3 && pw.length >= 12 && pw === pw2;

  async function submit() {
    setBusy(true); setErr(null);
    try {
      await api("POST", "/setup/initialize", {
        admin_username: username, admin_password: pw, language: (navigator.language || "ja").startsWith("en") ? "en" : "ja", ui_mode: mode, purpose,
        ai_enabled: ai, external_ai_sending: sending, session_cookie: true,
      }, { headers: { "X-Setup-Token": code.trim().toUpperCase() } });
      setPw(""); setPw2("");
      next();
    } catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  }

  if (step === "welcome") {
    return (
      <div className="onboard onboard--hero">
        <div className="hero">
          <p className="eyebrow eyebrow--reveal">{t("setup.welcome.eyebrow")}</p>
          <h1 className="hero__title reveal" style={{ ["--d" as any]: "80ms" }}>{t("setup.welcome.title")}</h1>
          <p className="hero__body reveal" style={{ ["--d" as any]: "160ms" }}>{t("setup.welcome.body")}</p>
          <div className="hero__features">
            {[["doc", "f1"], ["search", "f2"], ["shield", "f3"]].map(([icon, k], i) => (
              <Glass key={k} radius={24} variant="thin" className="feature reveal" style={{ ["--d" as any]: `${240 + i * 70}ms` }}>
                <Icon name={icon} size={22} stroke={1.5} />
                <strong>{t(`setup.welcome.${k}`)}</strong>
                <span>{t(`setup.welcome.${k}d`)}</span>
              </Glass>
            ))}
          </div>
          <div className="reveal" style={{ ["--d" as any]: "480ms" }}>
            <Button variant="prominent" size="lg" onClick={next}>{t("setup.start")}</Button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="onboard">
      <Glass radius={32} className="wizard" key={step}>
        {step !== "done" && (
          <div className="wizard__progress" aria-label={`${idx}/${STEPS.length - 2}`}>
            {STEPS.slice(1, -1).map((s, i) => <span key={s} className={i < idx ? "is-done" : ""} />)}
          </div>
        )}

        {step === "purpose" && (<>
          <h2>{t("setup.purpose.title")}</h2><p className="wizard__lede">{t("setup.purpose.body")}</p>
          <div className="choices">
            {["engineering", "office", "sales", "personal"].map((p) => (
              <button key={p} className={`choice${purpose === p ? " is-selected" : ""}`} onClick={() => setPurpose(p)} aria-pressed={purpose === p}>
                <span>{t(`setup.purpose.${p}`)}</span>{purpose === p && <Icon name="check" size={16} stroke={2.2} />}
              </button>))}
          </div>
        </>)}

        {step === "mode" && (<>
          <h2>{t("setup.mode.title")}</h2><p className="wizard__lede">{t("setup.mode.body")}</p>
          <div className="choices">
            {(["essential", "professional", "expert"] as const).map((m) => (
              <button key={m} className={`choice choice--stack${mode === m ? " is-selected" : ""}`} onClick={() => setMode(m)} aria-pressed={mode === m}>
                <strong>{m[0].toUpperCase() + m.slice(1)}{m === "essential" && <em className="badge badge--accent">{t("common.recommended")}</em>}</strong>
                <span>{t(`setup.mode.${m}`)}</span>
              </button>))}
          </div>
        </>)}

        {step === "account" && (<>
          <h2>{t("setup.account.title")}</h2><p className="wizard__lede">{t("setup.account.body")}</p>
          <div className="form">
            {!prefilled && <TextField label={t("setup.account.code")} hint={t("setup.account.codeHint")} value={code} maxLength={8}
              autoComplete="one-time-code" onChange={(e) => setCode(e.target.value.toUpperCase())} className="field__input mono" />}
            <TextField label={t("setup.account.username")} value={username} autoComplete="username" onChange={(e) => setUsername(e.target.value)} />
            <TextField label={t("setup.account.password")} hint={t("setup.account.passwordHint")} type="password" value={pw} autoComplete="new-password" onChange={(e) => setPw(e.target.value)} />
            <TextField label={t("setup.account.confirm")} type="password" value={pw2} autoComplete="new-password" onChange={(e) => setPw2(e.target.value)}
              error={pw2 && pw !== pw2 ? t("setup.account.mismatch") : undefined} />
          </div>
        </>)}

        {step === "ai" && (<>
          <h2>{t("setup.ai.title")}</h2><p className="wizard__lede">{t("setup.ai.body")}</p>
          <div className="choices choices--row">
            <button className={`choice${!ai ? " is-selected" : ""}`} onClick={() => setAi(false)}><span>{t("setup.ai.off")}</span></button>
            <button className={`choice${ai ? " is-selected" : ""}`} onClick={() => setAi(true)}><span>{t("setup.ai.on")}</span></button>
          </div>
        </>)}

        {step === "privacy" && (<>
          <h2>{t("setup.privacy.title")}</h2><p className="wizard__lede">{t("setup.privacy.body")}</p>
          <Segmented label={t("setup.privacy.title")} value={sending} onChange={setSending}
            options={(["disabled", "ask", "allowed"] as const).map((v) => ({ value: v, label: t(`privacy.${v}`) }))} />
        </>)}

        {step === "review" && (<>
          <h2>{t("setup.review.title")}</h2>
          <dl className="review">
            <div><dt>{t("setup.purpose.title")}</dt><dd>{t(`setup.purpose.${purpose}`)}</dd></div>
            <div><dt>{t("setup.mode.title")}</dt><dd>{mode}</dd></div>
            <div><dt>{t("setup.account.username")}</dt><dd>{username}</dd></div>
            <div><dt>{t("setup.ai.title")}</dt><dd>{ai ? t("setup.ai.on") : t("setup.ai.off")}</dd></div>
            <div><dt>{t("setup.privacy.title")}</dt><dd>{t(`privacy.${sending}`)}</dd></div>
          </dl>
          {err && <ErrorPanel error={err} />}
        </>)}

        {step === "done" && (
          <div className="done">
            <div className="done__mark"><Icon name="check" size={30} stroke={2.4} /></div>
            <h2>{t("setup.done.title")}</h2><p className="wizard__lede">{t("setup.done.body")}</p>
            <Button variant="prominent" size="lg" onClick={onDone}>{t("setup.done.open")}</Button>
          </div>
        )}

        {step !== "done" && (
          <div className="wizard__nav">
            <Button variant="plain" onClick={back}>{t("common.back")}</Button>
            {step === "review"
              ? <Button variant="prominent" onClick={submit} disabled={busy}>{busy ? "…" : t("common.continue")}</Button>
              : <Button variant="prominent" onClick={next} disabled={step === "account" && !accountOk}>{t("common.continue")}</Button>}
          </div>
        )}
      </Glass>
    </div>
  );
}
