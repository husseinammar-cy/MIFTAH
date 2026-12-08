import { FormEvent, useState } from "react";
import { api } from "../api";
import { useApp } from "../ctx";
import { Empty, ErrorBar, Panel, Pill, RiskBadge, Skeleton, StatusBadge, cmdText, fmtMins, fmtTime, usePoll } from "../components/ui";
import type { Grant, Host, Policy, Req, Template, User } from "../types";

const GENERAL = "General checks";
const ICONS: Record<string, string> = { "Web Admin": "🌐", "Network Admin": "📡", "System Admin": "🖥", "Regular Employee": "🔎", [GENERAL]: "🔎" };
const DESC: Record<string, string> = { "Web Admin": "Web server maintenance", "Network Admin": "Network & firewall checks", "System Admin": "Servers, accounts and OS", [GENERAL]: "Basic read-only health checks for everyone" };
const iconOf = (n: string) => ICONS[n] ?? "🧩";
/** a template belongs to every department it is restricted to, or to "General checks" when it is open to all */
const specsOf = (x: Template) => (x.departments.length ? x.departments.map(d => d.name) : [GENERAL]);

const STEPS = ["Submitted", "Waiting approval", "Signed", "Applied on host", "Expired"];

function Tracker({ req, grant }: { req: Req; grant?: Grant }) {
  const { t } = useApp();
  let done = 1, bad = -1;
  if (req.status === "rejected" || req.status === "cancelled" || req.status === "expired") { bad = 1; }
  else if (req.status === "approved") {
    done = 2;
    if (grant) { done = grant.status === "pending_apply" ? 3 : grant.status === "active" || grant.status === "revoke_pending" ? 4 : grant.status === "failed" ? 3 : 5; }
  }
  return (<div><div style={{ marginBottom: 8 }}><b>{req.template_title}</b> <span className="mono" style={{ color: "var(--mute)" }}>@ {req.host}</span> <StatusBadge status={req.status} /></div>
    <div className="tracker">{STEPS.map((s, i) => <div key={s} className={`tstep ${i < done ? "done" : ""} ${i === done && bad < 0 ? "now" : ""} ${i === bad ? "bad" : ""}`}><i>{i === bad ? "✕" : i < done ? "✓" : i + 1}</i>{t(s)}</div>)}</div>
    {bad >= 0 && <div style={{ color: "var(--crit)", fontSize: 12.5 }}>{req.status}{req.decision_note && ` — “${req.decision_note}”`}</div>}</div>);
}

export default function Requests({ me }: { me: User }) {
  const { t, toast } = useApp();
  const hosts = usePoll(() => api<Host[]>("/api/hosts"), 10000), tpls = usePoll(() => api<Template[]>("/api/templates"), 10000);
  const policies = usePoll(() => api<Policy[]>("/api/policies"), 10000);
  const reqs = usePoll(() => api<Req[]>("/api/requests"), 3000), grants = usePoll(() => api<Grant[]>("/api/grants"), 3000);
  const [hostId, setHostId] = useState(""), [tplId, setTplId] = useState(""), [mins, setMins] = useState(10), [why, setWhy] = useState("");
  const [err, setErr] = useState(""), [busy, setBusy] = useState(false), [tracked, setTracked] = useState<number | null>(null), [spec, setSpec] = useState("");
  const host = hosts.data?.find(h => String(h.id) === hostId);
  const tpl = tpls.data?.find(x => String(x.id) === tplId);

  function why403(x: Template): string | null {
    if (x.departments.length && !x.departments.some(d => d.id === me.department?.id)) return `${t("Not allowed")}: ${x.departments.map(d => d.name).join(", ")}`;
    if (!policies.data?.some(p => p.active && p.template_id === x.id && p.requester_role === me.role)) return `${t("Not allowed")}: no policy for role ${me.role}`;
    return null;
  }
  function cap(x: Template): number {
    const ps = (policies.data ?? []).filter(p => p.active && p.template_id === x.id && p.requester_role === me.role && (!host || p.host_tag === host.name || host.tags.includes(p.host_tag)));
    return ps.length ? Math.min(x.max_minutes, Math.max(...ps.map(p => p.max_minutes))) : x.max_minutes;
  }
  const maxM = tpl ? cap(tpl) : 60;
  function pick(x: Template) { if (why403(x)) return; setTplId(String(x.id)); setMins(m => Math.max(1, Math.min(m, cap(x)))); }

  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      const r = await api<Req>("/api/requests", "POST", { host_id: Number(hostId), template_id: Number(tplId), duration_minutes: mins, justification: why });
      toast("Request submitted — waiting for an approver."); setTracked(r.id); setWhy(""); reqs.reload();
    } catch (x) { setErr((x as Error).message); toast((x as Error).message, "err"); } finally { setBusy(false); }
  }
  const cancel = async (id: number) => { try { await api(`/api/requests/${id}/cancel`, "POST"); toast("Request cancelled"); } catch (x) { toast((x as Error).message, "err"); } reqs.reload(); };

  if (me.role === "auditor") return <><div className="top"><div><h1>{t("Ask for a key")}</h1></div></div><Empty>Auditors have read-only access.</Empty></>;
  // The server already hides what this user may not request; this is a second, defensive filter.
  const active = (tpls.data ?? []).filter(x => x.active && !why403(x));
  const specs = [...new Set(active.flatMap(specsOf))].sort((x, y) => (x === GENERAL ? 1 : y === GENERAL ? -1 : x.localeCompare(y)));
  const inSpec = active.filter(x => specsOf(x).includes(spec));
  const trackedReq = reqs.data?.find(r => r.id === (tracked ?? reqs.data?.[0]?.id));
  const trackedGrant = trackedReq && grants.data?.find(g => g.request_id === trackedReq.id);
  return (<>
    <div className="top"><div><h1>{t("Ask for a key")}</h1><p>Request one specific privilege, on one host, for a limited time. Nothing is granted by default.</p></div></div>
    <div className="grid g2">
      <div>
        <div className="cat">① {t("Choose your maintenance specialization")}</div>
        {!tpls.data ? <Skeleton rows={2} /> : !specs.length ? <Empty>No commands are available for your department.</Empty> :
          <div className="specs">{specs.map(n => <button key={n} type="button" className={`spec ${spec === n ? "sel" : ""}`} onClick={() => { setSpec(n); setTplId(""); }}>
            <span className="ic">{iconOf(n)}</span><b>{n}</b><small>{DESC[n] ?? ""}</small><span className="pill mute">{active.filter(x => specsOf(x).includes(n)).length} commands</span></button>)}</div>}
        {spec && <><div className="cat">② {t("Pick the command")} — {iconOf(spec)} {spec}</div>
          <div className="cards">{inSpec.map(x => (
            <button key={x.id} type="button" className={`rc ${String(x.id) === tplId ? "sel" : ""}`} onClick={() => pick(x)}>
              <h4>{x.title}</h4><code>{cmdText(x.commands[0])}</code>
              <div className="meta"><RiskBadge risk={x.risk} /><span>max {fmtMins(x.max_minutes)}</span></div></button>))}</div></>}
      </div>
      <div>
        <Panel title={`③ ${t("Request access")}`}>
          <ErrorBar msg={err} />
          <form className="form" onSubmit={submit}>
            <div><label htmlFor="h">{t("Target host")}</label><select id="h" value={hostId} onChange={e => setHostId(e.target.value)}><option value="">Select…</option>{hosts.data?.map(h => <option key={h.id} value={h.id}>{h.name} {h.online ? "●" : "○ offline"}</option>)}</select></div>
            {tpl ? <div className="cmdlist"><span style={{ color: "var(--mute)", fontSize: 12 }}>This will allow EXACTLY (nothing else), as <b>{tpl.run_as}</b>:</span>{tpl.commands.map((c, i) => <code key={i}>{cmdText(c)}</code>)}</div> : <div style={{ color: "var(--mute)", fontSize: 12.5 }}>← Choose a specialization, then a command.</div>}
            <div><label htmlFor="m">{t("Duration")}: <b style={{ color: "var(--brass)" }}>{fmtMins(mins)}</b></label><input id="m" type="range" min={1} max={maxM} value={Math.min(mins, maxM)} onChange={e => setMins(Number(e.target.value))} disabled={!tpl} /><div className="charcount">cap {fmtMins(maxM)}</div></div>
            <div><label htmlFor="w">{t("Justification")}</label><textarea id="w" maxLength={1000} value={why} onChange={e => setWhy(e.target.value)} placeholder="Ticket / incident and why this is needed (min 10 characters)" /><div className="charcount" style={{ color: why.length < 10 ? "var(--warn)" : undefined }}>{why.length} / 1000 (min 10)</div></div>
            <button className="btn pri" disabled={busy || !hostId || !tplId || why.length < 10}>{t("Submit request")}</button>
          </form>
        </Panel>
        {trackedReq && <Panel title="Progress" className="mt"><Tracker req={trackedReq} grant={trackedGrant} /></Panel>}
        <Panel title={t("My requests")} className="mt">{!reqs.data ? <Skeleton rows={2} /> : !reqs.data.length ? <Empty>{t("No requests yet.")}</Empty> :
          reqs.data.slice(0, 8).map(r => (<div key={r.id} className="host" style={{ alignItems: "start" }}><div style={{ flex: 1 }}>
            <b>{r.template_title}</b> <span className="mono" style={{ color: "var(--mute)" }}>@ {r.host} · {r.duration_minutes}m</span>
            <div style={{ color: "var(--mute)", fontSize: 12 }}>{fmtTime(r.created_at)}{r.decided_by && ` · ${r.decided_by}`}{r.decision_note && ` — “${r.decision_note}”`}</div></div>
            <StatusBadge status={r.status} />{r.status === "pending" && <button className="btn sm" onClick={() => cancel(r.id)}>{t("Cancel")}</button>}
            <button className="btn sm" onClick={() => setTracked(r.id)}>↳</button></div>))}</Panel>
      </div>
    </div></>);
}
void Pill;
