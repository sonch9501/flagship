import { useEffect, useRef } from "react";
import { useT } from "./i18n";
import { useRoute, useStore } from "./store";
import { Glass } from "../design-system/Glass";
import { Icon } from "../design-system/Icon";
import { Home } from "../features/home/Home";
import { Knowledge } from "../features/knowledge/Knowledge";
import { SettingsCenter } from "../features/settings/SettingsCenter";
import { Diagnostics } from "../features/diagnostics/Diagnostics";

const NAV = [
  { id: "home", icon: "home", key: "nav.home" },
  { id: "knowledge", icon: "book", key: "nav.knowledge" },
  { id: "settings", icon: "gear", key: "nav.settings" },
  { id: "diagnostics", icon: "pulse", key: "nav.diagnostics" },
];

export function Shell() {
  const t = useT();
  const { me, signOut } = useStore();
  const [route, go] = useRoute();
  const page = route[0];
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => { scroller.current?.scrollTo({ top: 0 }); }, [page]);

  return (
    <div className="shell">
      <Glass as="nav" radius={26} className="sidebar" aria-label="FLAGSHIP">
        <div className="sidebar__brand">
          <span className="wordmark">FLAGSHIP</span>
        </div>
        <ul className="sidebar__nav">
          {NAV.map((n) => (
            <li key={n.id}>
              <a href={`#/${n.id}`} className={`navitem${page === n.id ? " is-active" : ""}`} aria-current={page === n.id ? "page" : undefined}>
                <Icon name={n.icon} size={17} />
                <span>{t(n.key)}</span>
              </a>
            </li>
          ))}
        </ul>
        <div className="sidebar__foot">
          <div className="userchip">
            <span className="avatar">{me.username.slice(0, 1).toUpperCase()}</span>
            <span className="userchip__name">{me.username}<small>{me.role === "admin" ? "Administrator" : "Member"}</small></span>
          </div>
          <button className="iconbtn" onClick={signOut} title={t("common.signout")} aria-label={t("common.signout")}>
            <Icon name="signout" size={16} />
          </button>
        </div>
      </Glass>
      <main className={`main${page === "knowledge" ? " main--fixed" : ""}`} ref={scroller}>
        {page === "home" && <Home go={go} />}
        {page === "knowledge" && <Knowledge route={route} />}
        {page === "settings" && <SettingsCenter category={route[1]} go={go} />}
        {page === "diagnostics" && <Diagnostics />}
      </main>
    </div>
  );
}
