import { FormEvent, useState } from "react";
import { api, setToken } from "../api";
import Logo from "../components/Logo";
import { ErrorBar } from "../components/ui";
import { useApp } from "../ctx";

const DEMO = import.meta.env.DEV || import.meta.env.VITE_DEMO_MODE === "true";
const DEMO_PW = "Miftah#Demo2026";
const QUICK = [["admin", "Admin", "Full control"], ["sara", "Approver", "sara"], ["omar", "Employee", "omar · Web Admin"], ["layla", "Auditor", "layla"]];

export default function Login({ onDone }: { onDone: () => void }) {
  const [u, setU] = useState(""); const [p, setP] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const { t } = useApp();
  async function login(user: string, pw: string) {
    setBusy(true); setErr("");
    try { const r = await api<{ token: string }>("/api/auth/login", "POST", { username: user, password: pw }); setToken(r.token); onDone(); }
    catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); login(u, p); };
  return (<div className="login"><div className="card panel">
    <Logo size={54} /><h1>MIFTAH</h1><div className="sub">Verified Just‑In‑Time Access Control</div>
    <div className="login-credit">MIFTAH · Developed by <b>Hussein Ammar</b></div>
    <ErrorBar msg={err} />
    <form className="form" onSubmit={submit}>
      <div><label htmlFor="u">Username</label><input id="u" value={u} onChange={e => setU(e.target.value)} autoFocus autoComplete="username" /></div>
      <div><label htmlFor="p">Password</label><input id="p" type="password" value={p} onChange={e => setP(e.target.value)} autoComplete="current-password" /></div>
      <button className="btn pri" disabled={busy || !u || !p}>{busy ? "Verifying…" : t("Unlock")}</button>
    </form>
    {DEMO && <><div className="sub" style={{ margin: "22px 0 0" }}>{t("Demo quick login")}</div><div className="demo-cards">{QUICK.map(([user, role, hint]) => <button key={user} disabled={busy} onClick={() => login(user, DEMO_PW)}><b>{role}</b><small>{hint}</small></button>)}</div></>}
    <div className="principles"><span>Deny by default</span><span>Least privilege</span><span>Signed grants</span><span>Auto‑expiry</span></div>
  </div></div>);
}
