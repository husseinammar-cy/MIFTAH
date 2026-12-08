import { ReactNode, useEffect, useState } from "react";

export function fmtDur(s: number): string {
  s = Math.max(0, Math.floor(s));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  return h ? `${h}h ${String(m).padStart(2, "0")}m` : `${String(m).padStart(2, "0")}:${String(x).padStart(2, "0")}`;
}
export const fmtTime = (iso: string | number | null) => iso === null ? "—" : new Date(typeof iso === "number" ? iso * 1000 : iso).toLocaleString();

/** ticking clock: re-renders every second */
export function useNow(): number {
  const [n, setN] = useState(Date.now());
  useEffect(() => { const i = setInterval(() => setN(Date.now()), 1000); return () => clearInterval(i); }, []);
  return n;
}

/** The signature element: a cylinder dial whose notches burn out as the key expires. */
export function Dial({ expiresAt, issuedAt, size = 92, status }: { expiresAt: string; issuedAt: string; size?: number; status: string }) {
  const now = useNow();
  const total = (new Date(expiresAt).getTime() - new Date(issuedAt).getTime()) / 1000;
  const left = Math.max(0, (new Date(expiresAt).getTime() - now) / 1000);
  const frac = total > 0 ? Math.min(1, left / total) : 0;
  const N = 36, r = size / 2 - 6, c = size / 2;
  const lit = Math.ceil(frac * N);
  const color = status === "pending_apply" ? "var(--warn)" : status === "revoke_pending" ? "var(--crit)" : frac < 0.2 ? "var(--crit)" : "var(--brass)";
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`${fmtDur(left)} remaining`}>
      {Array.from({ length: N }, (_, i) => {
        const a = (i / N) * Math.PI * 2 - Math.PI / 2;
        const on = i < lit;
        return <line key={i} x1={c + Math.cos(a) * (r - 7)} y1={c + Math.sin(a) * (r - 7)} x2={c + Math.cos(a) * r} y2={c + Math.sin(a) * r}
          stroke={on ? color : "var(--line)"} strokeWidth={on ? 2.4 : 1.6} strokeLinecap="round" />;
      })}
      <text x={c} y={c + 1} textAnchor="middle" className="dial-t" fill="var(--text)" fontSize={size * 0.2}>{fmtDur(left)}</text>
      <text x={c} y={c + size * 0.17} textAnchor="middle" fill="var(--mute)" fontSize={size * 0.1} letterSpacing="1.5">{status === "pending_apply" ? "WAITING" : status === "revoke_pending" ? "REVOKING" : "LIVE"}</text>
    </svg>
  );
}

export const Pill = ({ tone, children }: { tone: "ok" | "warn" | "crit" | "mute" | "brass"; children: ReactNode }) => <span className={`pill ${tone}`}>{children}</span>;
export const riskTone = (r: string) => (r === "high" ? "crit" : r === "medium" ? "warn" : "ok") as "crit" | "warn" | "ok";
export const sevTone = (s: string) => (s === "critical" ? "crit" : s === "warning" ? "warn" : "mute") as "crit" | "warn" | "mute";
export const statusTone = (s: string) => ({ active: "ok", approved: "ok", pending: "warn", pending_apply: "warn", revoke_pending: "crit", revoked: "mute", expired: "mute", rejected: "crit", failed: "crit", cancelled: "mute" } as Record<string, "ok" | "warn" | "crit" | "mute">)[s] ?? "mute";
export const cmdText = (c: string[]) => c.join(" ");

export function Panel({ title, aside, children, className = "" }: { title?: ReactNode; aside?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={`panel ${className}`}>{(title || aside) && <header><h3>{title}</h3><div>{aside}</div></header>}{children}</section>;
}
export const Empty = ({ children }: { children: ReactNode }) => <div className="empty">{children}</div>;
export const ErrorBar = ({ msg }: { msg: string }) => msg ? <div className="errbar" role="alert">{msg}</div> : null;

export function usePoll<T>(fn: () => Promise<T>, ms = 3000): { data: T | null; err: string; reload: () => void } {
  const [data, setData] = useState<T | null>(null); const [err, setErr] = useState(""); const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    const run = () => fn().then(d => { if (alive) { setData(d); setErr(""); } }).catch(e => alive && setErr(String(e.message ?? e)));
    run(); const i = setInterval(run, ms);
    return () => { alive = false; clearInterval(i); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick, ms]);
  return { data, err, reload: () => setTick(t => t + 1) };
}

// ---------- additions: badges, skeletons, drawer, SVG charts ----------
export const StatusBadge = ({ status }: { status: string }) => <span className={`pill st-${status}`}>{status.replace("_", " ")}</span>;
export const RiskBadge = ({ risk }: { risk: string }) => <Pill tone={riskTone(risk)}>{risk}</Pill>;
export const Skeleton = ({ rows = 3, h = 54 }: { rows?: number; h?: number }) => <div>{Array.from({ length: rows }, (_, i) => <div key={i} className="skel" style={{ height: h }} />)}</div>;

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode }) {
  useEffect(() => { if (!open) return; const k = (e: KeyboardEvent) => e.key === "Escape" && onClose(); window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k); }, [open, onClose]);
  if (!open) return null;
  return <div className="drawer-wrap"><div className="scrim" onClick={onClose} /><aside className="drawer" role="dialog" aria-modal="true"><header><h3>{title}</h3><button className="btn sm" onClick={onClose} aria-label="Close">✕</button></header>{children}</aside></div>;
}

export function Confirm({ open, title, body, onYes, onNo, yesLabel = "Confirm" }: { open: boolean; title: string; body: ReactNode; onYes: () => void; onNo: () => void; yesLabel?: string }) {
  if (!open) return null;
  return <div className="drawer-wrap"><div className="scrim" onClick={onNo} /><div className="modal" role="alertdialog"><h3>{title}</h3><div style={{ margin: "12px 0 18px" }}>{body}</div><div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}><button className="btn" onClick={onNo}>Cancel</button><button className="btn pri" onClick={onYes}>{yesLabel}</button></div></div></div>;
}

/** Horizontal bars, plain SVG/CSS. */
export function BarChart({ data, colors }: { data: { label: string; value: number }[]; colors?: Record<string, string> }) {
  const max = Math.max(1, ...data.map(d => d.value));
  if (!data.length) return <Empty>No data yet.</Empty>;
  return <div className="bars">{data.map(d => <div className="bar" key={d.label}><span className="bl">{d.label}</span><div className="bt"><i style={{ width: `${(d.value / max) * 100}%`, background: colors?.[d.label] ?? "var(--brass)" }} /></div><b className="mono">{d.value}</b></div>)}</div>;
}

/** Area/line chart for a short daily series. */
export function LineChart({ points }: { points: { label: string; value: number }[] }) {
  const W = 420, H = 130, P = 18, max = Math.max(1, ...points.map(p => p.value));
  const x = (i: number) => P + (i * (W - 2 * P)) / Math.max(1, points.length - 1), y = (v: number) => H - P - (v / max) * (H - 2 * P);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
  return <svg viewBox={`0 0 ${W} ${H}`} className="linechart" role="img" aria-label="grants per day">
    <line x1={P} y1={H - P} x2={W - P} y2={H - P} stroke="var(--line)" />
    {points.length > 1 && <path d={`${d} L${x(points.length - 1)},${H - P} L${x(0)},${H - P} Z`} fill="var(--brass)" opacity=".12" />}
    <path d={d} fill="none" stroke="var(--brass)" strokeWidth="2" strokeLinejoin="round" />
    {points.map((p, i) => <circle key={i} cx={x(i)} cy={y(p.value)} r="2.6" fill="var(--brass)"><title>{p.label}: {p.value}</title></circle>)}
    <text x={P} y={H - 3} fontSize="9" fill="var(--mute)">{points[0]?.label.slice(5)}</text><text x={W - P} y={H - 3} fontSize="9" textAnchor="end" fill="var(--mute)">{points[points.length - 1]?.label.slice(5)}</text>
    <text x={W - P} y={12} fontSize="9" textAnchor="end" fill="var(--mute)">max {max}</text></svg>;
}

export const fmtMins = (m: number) => (m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? ` ${m % 60}m` : ""}` : `${m} min`);
