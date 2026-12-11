import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, setApiLanguage, setExpertDetail, type Me, type SettingItem } from "./api";
import { applyAppearance } from "./appearance";
import { Toasts, type ToastMsg } from "../design-system/controls";

type Store = {
  me: Me; effective: Record<string, any>; items: SettingItem[]; version: number;
  reload: () => Promise<void>; toast: (m: Omit<ToastMsg, "id">) => void; signOut: () => Promise<void>;
};
const Ctx = createContext<Store | null>(null);
export const useStore = () => useContext(Ctx)!;

export function StoreProvider({ me, children, onSignedOut, onLang }: { me: Me; children: ReactNode; onSignedOut: () => void; onLang: (l: string) => void }) {
  const [items, setItems] = useState<SettingItem[]>([]);
  const [version, setVersion] = useState(0);
  const [toasts, setToasts] = useState<ToastMsg[]>([]);
  const seq = useRef(0);
  const effective = Object.fromEntries(items.map((i) => [i.key, i.value]));

  const reload = useCallback(async () => {
    const r = await api<{ items: SettingItem[]; version: number }>("GET", "/settings?mode=expert");
    setItems(r.items); setVersion(r.version);
    const eff = Object.fromEntries(r.items.map((i) => [i.key, i.value]));
    applyAppearance(eff);
    setApiLanguage(eff["general.language"] ?? "ja");
    setExpertDetail(eff["general.ui_mode"] === "expert");
    onLang(eff["general.language"] ?? "ja");
    document.documentElement.lang = eff["general.language"] ?? "ja";
  }, [onLang]);

  useEffect(() => { reload().catch(() => undefined); }, [reload]);
  useEffect(() => {
    const mq = matchMedia("(prefers-color-scheme: light)");
    const h = () => applyAppearance(Object.fromEntries(items.map((i) => [i.key, i.value])));
    mq.addEventListener("change", h);
    return () => mq.removeEventListener("change", h);
  }, [items]);

  const toast = useCallback((m: Omit<ToastMsg, "id">) => {
    const id = ++seq.current;
    setToasts((t) => [...t.slice(-2), { ...m, id }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3200);
  }, []);

  const signOut = useCallback(async () => {
    try { await api("POST", "/auth/logout"); } finally { onSignedOut(); }
  }, [onSignedOut]);

  return (
    <Ctx.Provider value={{ me, effective, items, version, reload, toast, signOut }}>
      {children}
      <Toasts items={toasts} />
    </Ctx.Provider>
  );
}

export function useRoute(): [string[], (path: string) => void] {
  const parse = () => (location.hash.replace(/^#\/?/, "") || "home").split("/");
  const [route, setRoute] = useState(parse);
  useEffect(() => {
    const h = () => setRoute(parse());
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  return [route, (p: string) => { location.hash = "/" + p; }];
}
