import { useState } from "react";
import { api } from "../api";
import { usePoll } from "./ui";
import type { AuditEv, Drift, Me, Req } from "../types";

interface Note { id: string; text: string; tone: "info" | "warning" | "critical" }

export default function Bell({ me }: { me: Me }) {
  const can = (p: string) => me.permissions.includes(p);
  const key = `miftah_seen_${me.user.username}`;
  const [seen, setSeen] = useState<Set<string>>(() => new Set(JSON.parse(localStorage.getItem(key) ?? "[]")));
  const [open, setOpen] = useState(false);
  const { data } = usePoll<Note[]>(async () => {
    const out: Note[] = [];
    if (can("request:approve")) (await api<Req[]>("/api/requests?status=pending")).forEach(r => out.push({ id: `p${r.id}`, tone: "info", text: `New request: ${r.template_title} by ${r.requester} on ${r.host}` }));
    if (me.user.role === "employee") (await api<Req[]>("/api/requests")).filter(r => r.status === "approved" || r.status === "rejected").slice(0, 8).forEach(r => out.push({ id: `d${r.id}${r.status}`, tone: r.status === "rejected" ? "warning" : "info", text: `Your request “${r.template_title}” was ${r.status}${r.decided_by ? ` by ${r.decided_by}` : ""}` }));
    if (can("audit:read")) {
      (await api<AuditEv[]>("/api/audit?limit=15&severity=critical")).forEach(e => out.push({ id: `e${e.id}`, tone: "critical", text: `Critical: ${e.type.replace(/_/g, " ")} (${e.actor}${e.host ? ` @ ${e.host}` : ""})` }));
      (await api<Drift[]>("/api/drift")).filter(d => d.status === "open").slice(0, 5).forEach(d => out.push({ id: `f${d.id}`, tone: "warning", text: `Drift on ${d.host}: ${d.kind}` }));
    }
    return out;
  }, 5000);
  const unread = (data ?? []).filter(n => !seen.has(n.id)).length;
  function toggle() {
    if (!open) return setOpen(true);
    const all = new Set([...seen, ...(data ?? []).map(n => n.id)]); setSeen(all); localStorage.setItem(key, JSON.stringify([...all].slice(-300))); setOpen(false);
  }
  return (<div style={{ position: "relative" }}>
    <button className="ibtn" onClick={toggle} aria-label="Notifications">🔔{unread > 0 && <span className="bellcount">{unread}</span>}</button>
    {open && <div className="bellmenu">{!data?.length ? <div className="empty" style={{ border: 0 }}>Nothing new.</div> : data.slice(0, 12).map(n => <div key={n.id} className={`bn ${n.tone} ${seen.has(n.id) ? "" : "new"}`}>{n.text}</div>)}
      <div style={{ color: "var(--mute)", fontSize: 11, padding: "6px 10px" }}>Click the bell again to mark all as read.</div></div>}
  </div>);
}
