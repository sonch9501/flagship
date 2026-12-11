import { useCallback, useEffect, useState } from "react";
import { api, ApiError, setApiLanguage, type Me } from "./api";
import { applyAppearance } from "./appearance";
import { I18nProvider } from "./i18n";
import { StoreProvider } from "./store";
import { Shell } from "./Shell";
import { Setup } from "../features/onboarding/Setup";
import { Login } from "../features/onboarding/Login";
import { Backdrop } from "../components/Backdrop";
import { ErrorPanel } from "../components/ErrorPanel";
import { usePointerLight } from "../design-system/Glass";
import { Spinner } from "../design-system/controls";

type Phase = { k: "boot" } | { k: "setup" } | { k: "login" } | { k: "app"; me: Me } | { k: "error"; e: ApiError };

const browserLang = (navigator.language || "ja").startsWith("en") ? "en" : "ja";

export function App() {
  const [phase, setPhase] = useState<Phase>({ k: "boot" });
  const [lang, setLang] = useState(browserLang);
  usePointerLight();

  const boot = useCallback(async () => {
    applyAppearance({});
    setApiLanguage(browserLang);
    try {
      const s = await api<{ initialized: boolean }>("GET", "/setup/status");
      if (!s.initialized) return setPhase({ k: "setup" });
      try { setPhase({ k: "app", me: await api<Me>("GET", "/auth/me") }); }
      catch (e) { if (e instanceof ApiError && e.body.status === 401) setPhase({ k: "login" }); else throw e; }
    } catch (e) { setPhase({ k: "error", e: e as ApiError }); }
  }, []);
  useEffect(() => { boot(); }, [boot]);

  return (
    <I18nProvider lang={lang}>
      <Backdrop />
      {phase.k === "boot" && <div className="center-fill"><Spinner /></div>}
      {phase.k === "error" && <div className="center-fill"><ErrorPanel error={phase.e} onRetry={boot} /></div>}
      {phase.k === "setup" && <Setup onDone={boot} />}
      {phase.k === "login" && <Login onDone={boot} />}
      {phase.k === "app" && (
        <StoreProvider me={phase.me} onSignedOut={() => setPhase({ k: "login" })} onLang={setLang}>
          <Shell />
        </StoreProvider>
      )}
    </I18nProvider>
  );
}
