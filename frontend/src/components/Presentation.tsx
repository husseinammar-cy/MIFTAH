import { useState } from "react";

const STEPS: [string, string][] = [
  ["Login screen", "Show the credit line and the one-click demo accounts."],
  ["Terminal: denied", "sudo -u omar sudo -n id -u → denied. No standing privilege."],
  ["Employee: Ask for a key", "omar (Web Admin): note the greyed network/system commands. Request identity-check, 2 min."],
  ["Approver: Approvals", "sara approves. Mention self-approval is blocked."],
  ["Live Keyring", "The key card appears with its countdown ring."],
  ["Terminal: agent applied", "cat /etc/sudoers.d/miftah-* → one fixed rule. sudo … id -u prints 0; other commands denied."],
  ["Grant history → Timeline", "KEY SCREEN: open the grant, walk through each step, signature and grant id."],
  ["Expiry or Revoke", "Rule disappears; command denied again."],
  ["Security Ledger", "Press Verify chain → chain intact."],
  ["Reports", "Charts + export audit CSV / print as PDF."],
];

export default function Presentation({ onClose }: { onClose: () => void }) {
  const [done, setDone] = useState<number[]>(() => JSON.parse(localStorage.getItem("miftah_present") ?? "[]"));
  const toggle = (i: number) => { const n = done.includes(i) ? done.filter(x => x !== i) : [...done, i]; setDone(n); localStorage.setItem("miftah_present", JSON.stringify(n)); };
  const next = STEPS.findIndex((_, i) => !done.includes(i));
  return (<aside className="present" aria-label="Presentation checklist">
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}><h3>Presentation mode</h3><button className="btn sm" onClick={onClose}>✕</button></div>
    <p style={{ color: "var(--mute)", fontSize: 12.5 }}>{done.length}/{STEPS.length} steps · ~5 minutes</p>
    <ol style={{ paddingInlineStart: 18, margin: 0 }}>{STEPS.map(([t, d], i) => <li key={t} className={i === next ? "on" : ""}>
      <label style={{ display: "flex", gap: 8, textTransform: "none", letterSpacing: 0, fontSize: 13.5, color: "inherit", cursor: "pointer" }}>
        <input type="checkbox" style={{ width: "auto", marginTop: 3 }} checked={done.includes(i)} onChange={() => toggle(i)} />
        <span style={{ textDecoration: done.includes(i) ? "line-through" : undefined }}><b>{t}</b><br /><small style={{ color: "var(--mute)" }}>{d}</small></span></label></li>)}</ol>
    <button className="btn sm" style={{ marginTop: 14 }} onClick={() => { setDone([]); localStorage.removeItem("miftah_present"); }}>Reset</button>
  </aside>);
}
