import { api } from "../api";
import { useApp } from "../ctx";
import { BarChart, LineChart, Panel, Skeleton, usePoll } from "../components/ui";
import type { AuditEv, Stats } from "../types";

const csvCell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;

export default function Reports() {
  const { t, toast } = useApp();
  const st = usePoll(() => api<Stats>("/api/stats"), 10000);
  async function exportCsv() {
    try {
      const ev = await api<AuditEv[]>("/api/audit?limit=500");
      const rows = [["id", "time", "type", "severity", "actor", "host", "target", "details", "hash", "prev_hash"],
        ...ev.map(e => [e.id, new Date(e.ts * 1000).toISOString(), e.type, e.severity, e.actor, e.host, e.target, JSON.stringify(e.details), e.hash, e.prev_hash])];
      const url = URL.createObjectURL(new Blob(["﻿" + rows.map(r => r.map(csvCell).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: `miftah-audit-${new Date().toISOString().slice(0, 10)}.csv` });
      a.click(); URL.revokeObjectURL(url); toast(`Exported ${ev.length} audit events`);
    } catch (x) { toast((x as Error).message, "err"); }
  }
  const s = st.data;
  return (<>
    <div className="top"><div><h1>{t("Reports")}</h1><p>Usage statistics and evidence for the audit.</p></div>
      <div className="no-print" style={{ display: "flex", gap: 8 }}><button className="btn" onClick={exportCsv}>⬇ Export audit log (CSV)</button><button className="btn pri" onClick={() => window.print()}>🖨 Print / save as PDF</button></div></div>
    {!s ? <Skeleton rows={3} h={120} /> : <>
      <div className="grid g4" style={{ marginBottom: 18 }}>
        <Panel className="stat"><div className="n">{Object.values(s.requests_by_status).reduce((a, b) => a + b, 0)}</div><div className="l">Total requests</div></Panel>
        <Panel className="stat good"><div className="n">{s.approval_rate === null ? "—" : `${Math.round(s.approval_rate * 100)}%`}</div><div className="l">Approval rate</div></Panel>
        <Panel className="stat"><div className="n">{s.avg_approval_seconds === null ? "—" : `${Math.round(s.avg_approval_seconds)}s`}</div><div className="l">Avg time to approve</div></Panel>
        <Panel className={`stat ${s.open_drift ? "alert" : "good"}`}><div className="n">{s.open_drift}</div><div className="l">Open drift alerts</div></Panel>
      </div>
      <div className="grid g2e">
        <Panel title="Requests by status"><BarChart data={Object.entries(s.requests_by_status).map(([label, value]) => ({ label, value }))} /></Panel>
        <Panel title="Requests by department"><BarChart data={Object.entries(s.requests_by_department).map(([label, value]) => ({ label, value }))} /></Panel>
        <Panel title="Top 5 requested commands"><BarChart data={s.top_templates.map(x => ({ label: x.title, value: x.count }))} /></Panel>
        <Panel title={t("Grants per day (14 days)")}><LineChart points={s.grants_per_day.map(d => ({ label: d.date, value: d.count }))} /></Panel>
      </div></>}
    <p className="credit-line">MIFTAH report · generated {new Date().toLocaleString()} · Hussein Ammar</p></>);
}
