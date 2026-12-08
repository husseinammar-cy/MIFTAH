import { useMemo, useState } from "react";
import { api } from "../api";
import { useApp } from "../ctx";
import { Drawer, Empty, ErrorBar, Panel, RiskBadge, Skeleton, StatusBadge, cmdText, fmtDur, fmtTime, usePoll } from "../components/ui";
import type { Grant, TimelineEv } from "../types";

function explain(e: TimelineEv, g: Grant): string {
  const d = e.details as Record<string, unknown>;
  switch (e.type) {
    case "request_created": return `${e.actor} asked for “${g.template_title}” on ${g.host} for ${d.minutes ?? "?"} min (risk: ${d.risk ?? g.risk}).`;
    case "request_approved": return `${e.actor} reviewed the justification and approved it${d.note ? ` — “${d.note}”` : ""}.`;
    case "grant_signed": return `Signed with Ed25519 by the server. Signature starts with ${String(d.signature ?? "").slice(0, 24) || "…"}`;
    case "grant_applied": return `Verified and applied by the Linux agent on ${e.host || g.host}: signature checked, local allow-list checked, restricted sudoers rule written.`;
    case "grant_revoke_issued": return `A signed revocation was issued by ${e.actor} (${String(d.reason ?? "")}).`;
    case "grant_removed": return d.final_status === "expired" ? "Removed automatically at expiry — the sudoers rule no longer exists." : `Removed from the host (${String(d.final_status ?? "")}).`;
    case "grant_rejected_by_agent": return `The agent refused this grant: ${String(d.reason ?? "")}`;
    default: return e.type.replace(/_/g, " ");
  }
}

function TimelineDrawer({ g, onClose }: { g: Grant; onClose: () => void }) {
  const { t } = useApp();
  const ev = usePoll(() => api<TimelineEv[]>(`/api/grants/${g.id}/timeline`), 3000);
  return (<Drawer open onClose={onClose} title={<>{t("Timeline")} · {g.template_title}</>}>
    <>
      <div style={{ display: "grid", gap: 6, marginBottom: 18 }}>
        <div><StatusBadge status={g.status} /> <RiskBadge risk={g.risk} /></div>
        <div className="mono" style={{ fontSize: 12 }}>grant id: <b>{g.id}</b></div>
        <div className="mono" style={{ fontSize: 12 }}>{g.linux_username} @ {g.host} · approver {g.approver}</div>
        {g.commands.map((c, i) => <code key={i}>{cmdText(c)}</code>)}
      </div>
      {!ev.data ? <Skeleton /> : !ev.data.length ? <Empty>No events.</Empty> :
        <div className="tl">{ev.data.map((e, i) => <div key={i} className={`st ${e.type.includes("rejected") ? "critical" : ""}`}>
          <b>{e.type.replace(/_/g, " ")}</b><div className="t">{new Date(e.ts * 1000).toLocaleString()} · {e.actor}</div><p>{explain(e, g)}</p></div>)}
          {(g.status === "pending_apply" || g.status === "active") && <div className="st" style={{ opacity: .5 }}><b>… waiting</b><p>Next: automatic removal at {fmtTime(g.expires_at)}.</p></div>}</div>}
    </></Drawer>);
}

export default function Grants({ canRevoke, me }: { canRevoke: boolean; me: string }) {
  const { t, toast } = useApp();
  const { data, err, reload } = usePoll(() => api<Grant[]>("/api/grants"), 3000);
  const [fs, setFs] = useState(""), [fh, setFh] = useState(""), [fd, setFd] = useState(""), [q, setQ] = useState("");
  const [sel, setSel] = useState<Grant | null>(null);
  async function revoke(id: string) { try { await api(`/api/grants/${id}/revoke`, "POST", { reason: "manual revoke" }); toast("Revocation signed"); } catch (x) { toast((x as Error).message, "err"); } reload(); }
  const hosts = useMemo(() => [...new Set((data ?? []).map(g => g.host))], [data]);
  const rows = (data ?? []).filter(g => (!fs || g.status === fs) && (!fh || g.host === fh) && (!fd || g.issued_at.slice(0, 10) === fd) &&
    (!q || `${g.template_title} ${g.user} ${g.linux_username} ${g.approver} ${g.id} ${g.commands.map(cmdText).join(" ")}`.toLowerCase().includes(q.toLowerCase())));
  return (<>
    <div className="top"><div><h1>{t("Grant history")}</h1><p>Every key ever issued, from signature to removal from the host. Click a row for its timeline.</p></div></div>
    <ErrorBar msg={err} />
    <Panel>
      <div className="filters">
        <select value={fs} onChange={e => setFs(e.target.value)}><option value="">{t("Status")}: {t("All")}</option>{["pending_apply", "active", "revoke_pending", "revoked", "expired", "failed"].map(s => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</select>
        <select value={fh} onChange={e => setFh(e.target.value)}><option value="">{t("Host")}: {t("All")}</option>{hosts.map(h => <option key={h}>{h}</option>)}</select>
        <input type="date" value={fd} onChange={e => setFd(e.target.value)} aria-label="date" />
        <input style={{ flex: 1 }} placeholder={t("Search") + "…"} value={q} onChange={e => setQ(e.target.value)} />
      </div>
      {!data ? <Skeleton rows={4} /> : !rows.length ? <Empty>No grants match.</Empty> : <table><thead><tr><th>{t("Status")}</th><th>Who / where</th><th>Privilege</th><th>Approved by</th><th>Window</th><th /></tr></thead><tbody>
        {rows.map(g => <tr key={g.id} className="click" onClick={() => setSel(g)}><td><StatusBadge status={g.status} />{g.revoke_reason && <div style={{ color: "var(--mute)", fontSize: 11.5, marginTop: 3 }}>{g.revoke_reason}</div>}</td>
          <td><b className="mono">{g.linux_username}</b> @ <b className="mono">{g.host}</b><div style={{ color: "var(--mute)", fontSize: 12 }}>{g.user}</div></td>
          <td>{g.template_title} <RiskBadge risk={g.risk} /><div className="cmdlist" style={{ marginTop: 4 }}>{g.commands.map((c, i) => <code key={i}>{cmdText(c)}</code>)}</div></td>
          <td>{g.approver}</td><td className="mono" style={{ fontSize: 12 }}>{fmtTime(g.issued_at)}<br />→ {fmtTime(g.expires_at)}{g.remaining_seconds > 0 && <><br /><b style={{ color: "var(--brass)" }}>{fmtDur(g.remaining_seconds)} left</b></>}</td>
          <td onClick={e => e.stopPropagation()}>{(g.status === "active" || g.status === "pending_apply") && (canRevoke || g.user === me) && <button className="btn dng sm" onClick={() => revoke(g.id)}>{t("Revoke")}</button>}</td></tr>)}
      </tbody></table>}
    </Panel>
    {sel && <TimelineDrawer key={sel.id} g={sel} onClose={() => setSel(null)} />}
  </>);
}
