import { api } from "../api";
import { useState } from "react";
import Presentation from "../components/Presentation";
import { useApp } from "../ctx";
import { BarChart, Dial, Empty, ErrorBar, LineChart, Panel, Pill, RiskBadge, Skeleton, cmdText, fmtTime, sevTone, usePoll } from "../components/ui";
import type { Overview as OV, Stats } from "../types";

export function GrantTags({ grants, onRevoke }: { grants: OV["live_grants"]; onRevoke?: (id: string) => void }) {
  if (!grants.length) return <Empty>No live privileges. Every host is in its default‑deny state.</Empty>;
  return (<div className="tags">{grants.map(g => (
    <div key={g.id} className={`tag ${g.status}`}>
      <Dial expiresAt={g.expires_at} issuedAt={g.issued_at} status={g.status} />
      <div><h4>{g.template_title}</h4>
        <div className="meta"><b className="mono">{g.linux_username}</b> @ <b className="mono">{g.host}</b></div>
        <div className="meta">approved by {g.approver} · <RiskBadge risk={g.risk} /></div>
        {onRevoke && <button className="btn dng sm" style={{ marginTop: 8 }} onClick={() => onRevoke(g.id)}>Revoke now</button>}</div>
      <div className="cmd cmdlist">{g.commands.map((c, i) => <code key={i}>{cmdText(c)}</code>)}</div>
    </div>))}</div>);
}

const STATUS_COLORS: Record<string, string> = { approved: "var(--ok)", pending: "var(--warn)", rejected: "var(--crit)", cancelled: "var(--mute)", expired: "var(--mute)" };

export default function Overview({ canRevoke, canStats }: { canRevoke: boolean; canStats: boolean }) {
  const { t, toast } = useApp();
  const [present, setPresent] = useState(false);
  const { data, err, reload } = usePoll(() => api<OV>("/api/overview"), 3000);
  const stats = usePoll(() => canStats ? api<Stats>("/api/stats") : Promise.resolve(null), 8000);
  async function revoke(id: string) {
    try { await api(`/api/grants/${id}/revoke`, "POST", { reason: "revoked from dashboard" }); toast("Revocation signed and queued for the agent"); } catch (x) { toast((x as Error).message, "err"); }
    reload();
  }
  if (!data) return <><ErrorBar msg={err} /><Skeleton rows={2} h={90} /></>;
  const online = data.hosts.filter(h => h.online).length;
  const st = stats.data;
  return (<>
    <div className="top"><div><h1>{t("Live Keyring")}</h1><p>Real privileges currently held on real machines — refreshed every 3 seconds.</p></div>
      <button className="btn no-print" onClick={() => setPresent(p => !p)}>🎬 {t("Presentation mode")}</button></div>
    {present && <Presentation onClose={() => setPresent(false)} />}
    <div className="grid g5" style={{ marginBottom: 18 }}>
      <Panel className="stat"><div className="n">{data.live_grants.length}</div><div className="l">{t("Live privileges")}</div></Panel>
      <Panel className={`stat ${data.pending_requests ? "warnn" : ""}`}><div className="n">{data.pending_requests}</div><div className="l">{t("Awaiting approval")}</div></Panel>
      <Panel className={`stat ${online === data.hosts.length && data.hosts.length ? "good" : ""}`}><div className="n">{online}/{data.hosts.length}</div><div className="l">{t("Agents online")}</div></Panel>
      <Panel className={`stat ${data.open_drift ? "alert" : "good"}`}><div className="n">{data.open_drift}</div><div className="l">{t("Open drift alerts")}</div></Panel>
      <Panel className={`stat ${data.chain ? (data.chain.ok ? "good" : "alert") : ""}`}><div className="n">{data.chain ? (data.chain.ok ? "✓" : "✗") : "—"}</div><div className="l">{t("Audit chain")}{data.chain && ` · ${data.chain.count}`}</div></Panel>
    </div>
    <Panel title={t("Active keys")} aside={<span className="mono">{data.live_grants.length} live</span>}><GrantTags grants={data.live_grants} onRevoke={canRevoke ? revoke : undefined} /></Panel>
    {st && <div className="grid g2e mt">
      <Panel title={t("Requests by status")}><BarChart data={Object.entries(st.requests_by_status).map(([label, value]) => ({ label, value }))} colors={STATUS_COLORS} />
        <div className="meta" style={{ color: "var(--mute)", fontSize: 12, marginTop: 12 }}>Approval rate: <b>{st.approval_rate === null ? "—" : `${Math.round(st.approval_rate * 100)}%`}</b> · avg time to approve: <b>{st.avg_approval_seconds === null ? "—" : `${Math.round(st.avg_approval_seconds)}s`}</b></div></Panel>
      <Panel title={t("Grants per day (14 days)")}><LineChart points={st.grants_per_day.map(d => ({ label: d.date, value: d.count }))} /></Panel>
    </div>}
    <div className="grid g2 mt">
      <Panel title={t("Fleet")}>{data.hosts.length === 0 ? <Empty>No hosts registered.</Empty> : data.hosts.map(h => (
        <div className="host" key={h.id}><span className={`led ${h.online ? "on" : ""}`} /><div style={{ flex: 1 }}><b className="mono">{h.name}</b>
          <div className="meta" style={{ color: "var(--mute)", fontSize: 12 }}>{h.tags.join(" · ") || "no tags"} · seen {fmtTime(h.last_seen)}</div></div>
          <Pill tone="mute">{h.reported_grants.length} grants on host</Pill></div>))}</Panel>
      {data.recent_events.length > 0 && <Panel title={t("Latest security events")}>{data.recent_events.map(e => (
        <div className="ev" key={e.id}><i className={e.severity} /><div><b className="mono">{e.type}</b> <Pill tone={sevTone(e.severity)}>{e.severity}</Pill>
          <div style={{ color: "var(--mute)", fontSize: 12 }}>{e.actor}{e.host && ` → ${e.host}`}{e.target && ` · ${e.target}`}</div></div>
          <span className="mono" style={{ color: "var(--mute)", fontSize: 11 }}>{new Date(e.ts * 1000).toLocaleTimeString()}</span></div>))}</Panel>}
    </div></>);
}
