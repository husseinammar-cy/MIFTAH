import { useState } from "react";
import { api } from "../api";
import { Empty, ErrorBar, Panel, Pill, fmtTime, sevTone, usePoll } from "../components/ui";
import type { Drift, Host } from "../types";

export default function Fleet({ isAdmin }: { isAdmin: boolean }) {
  const hosts = usePoll(() => api<Host[]>("/api/hosts"), 3000), drift = usePoll(() => api<Drift[]>("/api/drift"), 3000);
  const [name, setName] = useState(""), [tags, setTags] = useState("demo"), [token, setToken] = useState(""), [err, setErr] = useState("");
  async function add() { setErr(""); try { const r = await api<{ agent_token: string }>("/api/hosts", "POST", { name, tags }); setToken(r.agent_token); setName(""); hosts.reload(); } catch (x) { setErr((x as Error).message); } }
  async function resolve(id: number) { await api(`/api/drift/${id}/resolve`, "POST"); drift.reload(); }
  return (<>
    <div className="top"><div><h1>Fleet & Drift</h1><p>Actual state reported by each agent, and every unauthorized change to sudo configuration it detected.</p></div></div>
    <ErrorBar msg={err || hosts.err || drift.err} />
    <div className="grid g2">
      <Panel title="Hosts">{hosts.data?.map(h => <div className="host" key={h.id}><span className={`led ${h.online ? "on" : ""}`} /><div style={{ flex: 1 }}><b className="mono">{h.name}</b>
        <div style={{ color: "var(--mute)", fontSize: 12 }}>{h.tags.join(" · ")} · agent {h.agent_version ?? "never connected"} · seen {fmtTime(h.last_seen)}</div>
        {h.reported_grants.length > 0 && <div className="mono" style={{ fontSize: 11, color: "var(--brass)" }}>on host now: {h.reported_grants.map(g => g.slice(0, 8)).join(", ")}</div>}</div>
        <Pill tone={h.online ? "ok" : "crit"}>{h.online ? "online" : "offline"}</Pill></div>)}
        {isAdmin && <div className="form" style={{ marginTop: 14, borderTop: "1px solid var(--line)", paddingTop: 14 }}>
          <div className="row"><input placeholder="hostname" value={name} onChange={e => setName(e.target.value)} /><input placeholder="tags (comma)" value={tags} onChange={e => setTags(e.target.value)} /></div>
          <button className="btn" disabled={!name} onClick={add}>Register host</button>
          {token && <div className="okbar">Agent token (shown once):<br /><code>{token}</code></div>}</div>}
      </Panel>
      <Panel title="Drift alerts">{!drift.data?.length ? <Empty>No unauthorized changes detected.</Empty> : drift.data.map(a => <div className="ev" key={a.id} style={{ gridTemplateColumns: "8px 1fr auto" }}>
        <i className={a.severity} /><div><b className="mono">{a.kind}</b> <Pill tone={sevTone(a.severity)}>{a.severity}</Pill> {a.remediated && <Pill tone="ok">auto‑remediated</Pill>} {a.status === "resolved" && <Pill tone="mute">resolved</Pill>}
          <div className="mono" style={{ fontSize: 12 }}>{a.host} · {a.file}</div><div style={{ color: "var(--mute)", fontSize: 12 }}>{a.detail} · seen {a.count}× · last {fmtTime(a.last_seen)}</div></div>
        {isAdmin && a.status === "open" && <button className="btn sm" onClick={() => resolve(a.id)}>Resolve</button>}</div>)}</Panel>
    </div></>);
}
