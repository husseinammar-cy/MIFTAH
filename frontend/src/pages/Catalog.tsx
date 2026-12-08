import { useState } from "react";
import { api } from "../api";
import { Empty, ErrorBar, Panel, Pill, cmdText, riskTone, usePoll } from "../components/ui";
import type { Department, Policy, Template } from "../types";

export default function Catalog({ isAdmin }: { isAdmin: boolean }) {
  const tpls = usePoll(() => api<Template[]>("/api/templates"), 5000), pols = usePoll(() => api<Policy[]>("/api/policies"), 5000);
  const [err, setErr] = useState("");
  const deps = usePoll(() => api<Department[]>("/api/departments"), 10000);
  const [f, setF] = useState({ key: "", title: "", path: "", args: [] as string[], max: 30, risk: "low", deps: [] as number[] });
  const setArg = (i: number, v: string) => setF({ ...f, args: f.args.map((a, j) => (j === i ? v : a)) });
  const [p, setP] = useState({ name: "", template_id: "", role: "employee", host_tag: "", max: 15 });
  const run = async (fn: () => Promise<unknown>) => { setErr(""); try { await fn(); tpls.reload(); pols.reload(); } catch (x) { setErr((x as Error).message); } };
  return (<>
    <div className="top"><div><h1>Catalog & Policies</h1><p>The only privileges that can ever exist, and who may ask for them. Anything not listed here is denied.</p></div></div>
    <ErrorBar msg={err} />
    <div className="grid g2">
      <Panel title="Privilege templates">{tpls.data?.map(t => <div className="host" key={t.id} style={{ alignItems: "start", opacity: t.active ? 1 : .45 }}><div style={{ flex: 1 }}>
        <b>{t.title}</b> <span className="mono" style={{ color: "var(--mute)" }}>{t.key}</span> <Pill tone={riskTone(t.risk)}>{t.risk}</Pill>
        <div style={{ marginTop: 3 }}>{t.departments.length ? t.departments.map(d => <span key={d.id} className="pill brass" style={{ marginInlineEnd: 4 }}>{d.name}</span>) : <span className="pill mute">all departments</span>}</div>
        <div className="cmdlist" style={{ marginTop: 4 }}>{t.commands.map((c, i) => <code key={i}>{cmdText(c)}</code>)}</div></div>
        <span className="mono" style={{ color: "var(--mute)" }}>≤{t.max_minutes}m</span>
        {isAdmin && t.active && <button className="btn sm dng" onClick={() => run(() => api(`/api/templates/${t.id}/deactivate`, "POST"))}>Disable</button>}</div>)}
        {isAdmin && <div className="form" style={{ marginTop: 14, borderTop: "1px solid var(--line)", paddingTop: 14 }}>
          <div className="row"><input placeholder="key (e.g. restart-nginx)" value={f.key} onChange={e => setF({ ...f, key: e.target.value })} /><input placeholder="title" value={f.title} onChange={e => setF({ ...f, title: e.target.value })} /></div>
          <div><label>Command (fixed argv — no shells, no wildcards)</label>
            <input className="mono" placeholder="/usr/bin/systemctl" value={f.path} onChange={e => setF({ ...f, path: e.target.value })} />
            {f.args.map((a, i) => <div key={i} style={{ display: "flex", gap: 6, marginTop: 6 }}><input className="mono" placeholder={`argument ${i + 1}`} value={a} onChange={e => setArg(i, e.target.value)} /><button type="button" className="btn sm dng" onClick={() => setF({ ...f, args: f.args.filter((_, j) => j !== i) })}>✕</button></div>)}
            <button type="button" className="btn sm" style={{ marginTop: 6 }} onClick={() => setF({ ...f, args: [...f.args, ""] })}>+ argument</button>
            {f.path && <div style={{ marginTop: 6 }}><code>{[f.path, ...f.args].join(" ")}</code></div>}</div>
          <div><label>Allowed departments (none selected = everyone)</label><div className="chips">{deps.data?.map(d => <label key={d.id} className={`pill ${f.deps.includes(d.id) ? "brass" : "mute"}`} style={{ cursor: "pointer", margin: 0, textTransform: "none" }}><input type="checkbox" style={{ display: "none" }} checked={f.deps.includes(d.id)} onChange={() => setF({ ...f, deps: f.deps.includes(d.id) ? f.deps.filter(x => x !== d.id) : [...f.deps, d.id] })} />{d.name}</label>)}</div></div>
          <div className="row"><input type="number" value={f.max} onChange={e => setF({ ...f, max: Number(e.target.value) })} /><select value={f.risk} onChange={e => setF({ ...f, risk: e.target.value })}><option>low</option><option>medium</option><option>high</option></select></div>
          <button className="btn" onClick={() => run(() => api("/api/templates", "POST", { key: f.key, title: f.title, commands: [[f.path.trim(), ...f.args.map(x => x.trim()).filter(Boolean)]], max_minutes: f.max, risk: f.risk, department_ids: f.deps }))}>Add template</button></div>}
      </Panel>
      <Panel title="Policies">{!pols.data?.length ? <Empty>No policies — everything is denied.</Empty> : pols.data.map(x => <div className="host" key={x.id} style={{ opacity: x.active ? 1 : .45 }}><div style={{ flex: 1 }}><b>{x.name}</b>
        <div className="mono" style={{ color: "var(--mute)", fontSize: 12 }}>{x.requester_role} · host/tag “{x.host_tag}” · ≤{x.max_minutes}m · approver: {x.approver_role}</div></div>
        {isAdmin && x.active && <button className="btn sm dng" onClick={() => run(() => api(`/api/policies/${x.id}/deactivate`, "POST"))}>Disable</button>}</div>)}
        {isAdmin && <div className="form" style={{ marginTop: 14, borderTop: "1px solid var(--line)", paddingTop: 14 }}>
          <input placeholder="policy name" value={p.name} onChange={e => setP({ ...p, name: e.target.value })} />
          <div className="row"><select value={p.template_id} onChange={e => setP({ ...p, template_id: e.target.value })}><option value="">privilege…</option>{tpls.data?.filter(t => t.active).map(t => <option key={t.id} value={t.id}>{t.key}</option>)}</select>
            <select value={p.role} onChange={e => setP({ ...p, role: e.target.value })}><option>employee</option><option>approver</option><option>admin</option></select></div>
          <div className="row"><input placeholder="host or tag (never *)" value={p.host_tag} onChange={e => setP({ ...p, host_tag: e.target.value })} /><input type="number" value={p.max} onChange={e => setP({ ...p, max: Number(e.target.value) })} /></div>
          <button className="btn" onClick={() => run(() => api("/api/policies", "POST", { name: p.name, template_id: Number(p.template_id), requester_role: p.role, host_tag: p.host_tag, max_minutes: p.max }))}>Add policy</button></div>}
      </Panel>
    </div></>);
}
