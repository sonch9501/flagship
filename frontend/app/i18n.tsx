import { createContext, useContext, type ReactNode } from "react";
import ja from "../locales/ja.json";
import en from "../locales/en.json";

const dicts: Record<string, Record<string, string>> = { ja, en };
const Ctx = createContext<string>("ja");

export function I18nProvider({ lang, children }: { lang: string; children: ReactNode }) {
  return <Ctx.Provider value={dicts[lang] ? lang : "ja"}>{children}</Ctx.Provider>;
}

export function useT() {
  const lang = useContext(Ctx);
  const d = dicts[lang];
  return (key: string, vars?: Record<string, string>) => {
    let s = d[key] ?? dicts.ja[key] ?? key;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, v);
    return s;
  };
}
export const useLang = () => useContext(Ctx);
