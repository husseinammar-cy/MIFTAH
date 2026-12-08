import { useState } from "react";
import { api } from "../api";
import { useApp } from "../ctx";
import { Confirm, Empty, ErrorBar, Panel, Pill, RiskBadge, Skeleton, StatusBadge, cmdText, fmtTime, usePoll } from "../components/ui";
import type { Req } from "../types";

export default function Approvals({ me }: { me: string }) {
  const { t, toast } = useApp();
  const { data, err, reload } = usePoll(() => api<Req[]>("/api/requests"), 3000);
  const [notes, setNotes] = useState<Record<number, string>>({}), [mins, setMins] = useState<Record<number, number>>({});
  const [confirm, setConfirm] = useState<Req | null>(null);
  async function act(r: Req, kind: "approve" | "reject") {
    try { await api(`/api/requests/${r.id}/${kind}`, "POST", { note: notes[r.id] ?? "", duration_minutes: kind === "approve" ? mins[r.id] || undefined : undefined }); toast(kind === "approve" ? "Approved — grant signed with Ed25519" : "Request rejected"); }
    catch (x) { toast((x as Error).message, "err"); }
    reload();
  }
  const pending = data?.filter(r => r.status === "pending") ?? [], done = data?.filter(r => r.status !== "pending").slice(0, 8) ?? [];
  return (<>
    <div className="top"><div><h1>{t("Approvals")}</h1><p>Approving signs an Ed25519 grant that the target agent verifies independently. You can shorten a request, never extend it.</p></div></div>
    <ErrorBar msg={err} />
    <Confirm open={!!confirm} title="High-risk command" yesLabel="Approve & sign" onNo={() => setConfirm(null)} onYes={() => { const r = confirm!; setConfirm(null); act(r, "approve"); }}
      body={confirm && <><p style={{ margin: "0 0 8px" }}>You are about to grant <b>{confirm.requester}</b> a <RiskBadge risk={confirm.risk} /> privilege on <b className="mono">{confirm.host}</b>:</p><code>{cmdText(confirm.commands[0])}</code><p style={{ marginBottom: 0, fontStyle: "italic" }}>“{confirm.justification}”</p></>} />
    <Panel title={t("Waiting for a decision")} aside={<Pill tone="brass">{pending.length}</Pill>}>
      {!data ? <Skeleton /> : !pending.length ? <Empty>{t("Nothing pending.")}</Empty> : pending.map(r => (
        <div key={r.id} className="host" style={{ alignItems: "start", flexWrap: "wrap" }}>
          <div style={{ flex: "1 1 340px" }}><b>{r.template_title}</b> <RiskBadge risk={r.risk} />
            <div className="mono" style={{ color: "var(--mute)" }}>{r.requester}{r.department && ` (${r.department})`} → {r.host} · {r.duration_minutes} min · {fmtTime(r.created_at)}</div>
            <div className="cmdlist" style={{ margin: "6px 0" }}>{r.commands.map((c, i) => <code key={i}>{cmdText(c)}</code>)}</div>
            <div style={{ fontStyle: "italic" }}>“{r.justification}”</div></div>
          {r.requester === me ? <Pill tone="mute">your own request — self‑approval is blocked</Pill> :
            <div style={{ display: "grid", gap: 8, width: 250 }}>
              <input type="number" min={1} max={r.duration_minutes} placeholder={`shorter duration? (≤ ${r.duration_minutes} min)`} onChange={e => setMins({ ...mins, [r.id]: Number(e.target.value) })} />
              <input placeholder="note (optional)" onChange={e => setNotes({ ...notes, [r.id]: e.target.value })} />
              <div style={{ display: "flex", gap: 8 }}><button className="btn pri" style={{ flex: 1 }} onClick={() => r.risk === "high" ? setConfirm(r) : act(r, "approve")}>{t("Approve & sign")}</button><button className="btn dng" onClick={() => act(r, "reject")}>{t("Reject")}</button></div></div>}
        </div>))}
    </Panel>
    <Panel title={t("Recently decided")} className="mt">{done.length === 0 ? <Empty>—</Empty> : done.map(r => <div key={r.id} className="host"><div style={{ flex: 1 }}><b>{r.template_title}</b> <span className="mono" style={{ color: "var(--mute)" }}>{r.requester} @ {r.host}</span></div><StatusBadge status={r.status} /><span style={{ color: "var(--mute)" }}>{r.decided_by}</span></div>)}</Panel>
  </>);
}
