import { Fragment, useState } from "react";
import { api } from "../api";
import { useApp } from "../ctx";
import { ErrorBar, Panel, Pill, sevTone, usePoll } from "../components/ui";
import type { AuditEv, Chain } from "../types";

export default function Ledger() {
  const { t } = useApp();
  const [sev, setSev] = useState("");
  const ev = usePoll(() => api<AuditEv[]>(`/api/audit?limit=150${sev ? `&severity=${sev}` : ""}`), 3000);
  const ch = usePoll(() => api<Chain>("/api/audit/verify"), 8000);
  const [open, setOpen] = useState<number | null>(null);
  const [vs, setVs] = useState<"idle" | "run" | Chain>("idle");
  async function verify() {
    setVs("run");
    const [r] = await Promise.all([api<Chain>("/api/audit/verify"), new Promise(res => setTimeout(res, 1400))]).catch(() => [null]);
    setVs(r ?? "idle"); ch.reload();
  }
  const rows = ev.data ?? [];
  return (<>
    <div className="top"><div><h1>{t("Security Ledger")}</h1><p>Append‑only. Each entry is chained to the previous with SHA‑256 — editing history breaks the chain.</p></div></div>
    <div className="verify">
      <button className="btn pri bigbtn" onClick={verify} disabled={vs === "run"}>⛓ Verify chain</button>
      {vs === "run" && <><div className="scan"><i /></div><span className="mono" style={{ color: "var(--mute)" }}>recomputing every hash…</span></>}
      {vs !== "run" && vs !== "idle" && <div className={`vres ${vs.ok ? "ok" : "bad"}`}>{vs.ok ? `✓ Chain intact — ${vs.count} entries verified` : `✗ Chain BROKEN at entry #${vs.broken_at}`}<div className="hash">head {vs.head}</div></div>}
      {vs === "idle" && ch.data && <span className="mono" style={{ color: "var(--mute)" }}><Pill tone={ch.data.ok ? "ok" : "crit"}>{ch.data.ok ? "last check: intact" : `broken at #${ch.data.broken_at}`}</Pill> {ch.data.count} entries</span>}
    </div>
    <ErrorBar msg={ev.err} />
    <Panel title="Events" aside={<select value={sev} onChange={e => setSev(e.target.value)} style={{ width: 140 }}><option value="">all severities</option><option>info</option><option>warning</option><option>critical</option></select>}>
      <table><thead><tr><th>Time</th><th>Event</th><th>Actor</th><th>Host / target</th><th>Hash ← prev</th><th /></tr></thead><tbody>
        {rows.map((e, i) => { const linked = i + 1 < rows.length ? rows[i + 1].hash === e.prev_hash : true; return <Fragment key={e.id}><tr onClick={() => setOpen(open === e.id ? null : e.id)} style={{ cursor: "pointer" }}>
          <td className="mono" style={{ fontSize: 12, whiteSpace: "nowrap" }}>{new Date(e.ts * 1000).toLocaleString()}</td>
          <td><b className="mono">{e.type}</b></td><td>{e.actor}</td><td className="mono" style={{ fontSize: 12 }}>{e.host} {e.target}</td>
          <td><div className="link"><span className="h">{e.hash.slice(0, 8)}</span><span className={linked ? "ok" : ""} style={linked ? undefined : { color: "var(--crit)" }}>{linked ? "⟵⛓" : "⟵✗"}</span><span className="p">{e.prev_hash.slice(0, 8)}</span></div></td>
          <td><Pill tone={sevTone(e.severity)}>{e.severity}</Pill></td></tr>
          {open === e.id && <tr><td colSpan={6}><pre className="mono" style={{ margin: 0, whiteSpace: "pre-wrap", color: "var(--mute)" }}>{JSON.stringify(e.details, null, 2)}</pre>
            <div className="hash">#{e.id} hash {e.hash}<br />prev {e.prev_hash}</div></td></tr>}</Fragment>; })}
      </tbody></table></Panel></>);
}
