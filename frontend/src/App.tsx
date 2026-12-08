import { useEffect, useState } from "react";
import { api, hasToken, setToken } from "./api";
import { useApp } from "./ctx";
import Logo from "./components/Logo";
import About from "./pages/About";
import Bell from "./components/Bell";
import Departments from "./pages/Departments";
import Hosts from "./pages/Hosts";
import Reports from "./pages/Reports";
import Users from "./pages/Users";
import Approvals from "./pages/Approvals";
import Catalog from "./pages/Catalog";
import Fleet from "./pages/Fleet";
import Grants from "./pages/Grants";
import Ledger from "./pages/Ledger";
import Login from "./pages/Login";
import Overview from "./pages/Overview";
import Requests from "./pages/Requests";
import { usePoll } from "./components/ui";
import type { Me, Req } from "./types";

type PageKey = "overview" | "request" | "approvals" | "grants" | "fleet" | "catalog" | "ledger" | "reports" | "users" | "departments" | "hosts" | "about";

export default function App() {
  const [authed, setAuthed] = useState(hasToken());
  const [me, setMe] = useState<Me | null>(null);
  const [page, setPage] = useState<PageKey>((location.hash.slice(1) as PageKey) || "overview");
  useEffect(() => { if (authed) api<Me>("/api/me").then(setMe).catch(() => setAuthed(false)); }, [authed]);
  useEffect(() => { location.hash = page; }, [page]);
  if (!authed) return <Login onDone={() => setAuthed(true)} />;
  if (!me) return null;
  return <Shell me={me} page={page} setPage={setPage} />;
}

function Shell({ me, page, setPage }: { me: Me; page: PageKey; setPage: (p: PageKey) => void }) {
  const { t, lang, setLang, theme, toggleTheme } = useApp();
  const can = (p: string) => me.permissions.includes(p);
  const pend = usePoll(() => can("request:approve") ? api<Req[]>("/api/requests?status=pending") : Promise.resolve([]), 4000);
  const nav: { k: PageKey; label: string; icon: string; show: boolean; badge?: number }[] = [
    { k: "overview", label: "Live Keyring", icon: "◉", show: true },
    { k: "request", label: "Ask for a key", icon: "✚", show: can("request:create") || me.user.role === "auditor" },
    { k: "approvals", label: "Approvals", icon: "✔", show: can("request:approve"), badge: pend.data?.length },
    { k: "grants", label: "Grant history", icon: "⌛", show: true },
    { k: "fleet", label: "Fleet & Drift", icon: "▣", show: can("drift:read") },
    { k: "catalog", label: "Catalog & Policies", icon: "☰", show: true },
    { k: "ledger", label: "Security Ledger", icon: "⛓", show: can("audit:read") },
    { k: "reports", label: "Reports", icon: "▤", show: can("audit:read") },
    { k: "users", label: "Users", icon: "☺", show: can("user:write") },
    { k: "departments", label: "Departments", icon: "⌂", show: can("user:write") },
    { k: "hosts", label: "Hosts", icon: "▥", show: can("host:write") },
    { k: "about", label: "About", icon: "ⓘ", show: true },
  ];
  const isAdmin = me.user.role === "admin";
  const cur = nav.find(n => n.k === page) ?? nav[0];
  const name = me.user.full_name || me.user.username;
  return (<div className="shell">
    <aside className="rail">
      <div className="brand"><Logo /><div><b>MIFTAH</b><small>JUST‑IN‑TIME ACCESS</small></div></div>
      {nav.filter(n => n.show).map(n => <button key={n.k} className={`nav ${page === n.k ? "on" : ""}`} onClick={() => setPage(n.k)}><span aria-hidden>{n.icon}</span>{t(n.label)}{!!n.badge && <span className="badge">{n.badge}</span>}</button>)}
      <div className="who"><div className="rail-credit" style={{ padding: 0 }}>© 2026 Hussein Ammar — All rights reserved</div></div>
    </aside>
    <main className="main">
      <div className="topbar">
        <div><div className="crumbs">MIFTAH / <b>{t(cur.label)}</b></div></div>
        <div className="tb-r">
          <button className="ibtn" onClick={toggleTheme} title="Theme">{theme === "dark" ? "☀ " + t("Light") : "☾ " + t("Dark")}</button>
          <button className="ibtn" onClick={() => setLang(lang === "en" ? "ar" : "en")}>{lang === "en" ? "العربية" : "English"}</button>
          <Bell me={me} />
          <div className="chip"><span className="av">{name[0]?.toUpperCase()}</span><div><b>{name}</b><small>{me.user.role}{me.user.department && ` · ${me.user.department.name}`}</small></div></div>
          <button className="ibtn" onClick={() => { setToken(null); location.reload(); }}>🔒 {t("Lock")}</button>
        </div>
      </div>
      {page === "overview" && <Overview canRevoke={can("grant:revoke")} canStats={can("audit:read")} />}
      {page === "request" && <Requests me={me.user} />}
      {page === "approvals" && can("request:approve") && <Approvals me={me.user.username} />}
      {page === "grants" && <Grants canRevoke={can("grant:revoke")} me={me.user.username} />}
      {page === "fleet" && can("drift:read") && <Fleet isAdmin={isAdmin} />}
      {page === "catalog" && <Catalog isAdmin={isAdmin} />}
      {page === "ledger" && can("audit:read") && <Ledger />}
      {page === "reports" && can("audit:read") && <Reports />}
      {page === "users" && can("user:write") && <Users meId={me.user.id} />}
      {page === "departments" && can("user:write") && <Departments />}
      {page === "hosts" && can("host:write") && <Hosts />}
      {page === "about" && <About />}
    </main></div>);
}
