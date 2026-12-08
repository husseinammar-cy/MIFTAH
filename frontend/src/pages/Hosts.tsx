import { useState } from "react";
import { api } from "../api";
import { useApp } from "../ctx";
import { Panel, Pill, Skeleton, fmtTime, usePoll } from "../components/ui";
import type { Host } from "../types";

export default function Hosts() {
  const { t, toast } = useApp();
  const hosts = usePoll(() => api<Host[]>("/api/hosts"), 4000);
  const [name, setName] = useState(""), [tags, setTags] = useState("demo,web"), [token, setToken] = useState<{ host: string; value: string } | null>(null);
  async function reg() { try { const r = await api<{ agent_token: string }>("/api/hosts", "POST", { name, tags }); setToken({ host: name, value: r.agent_token }); setName(""); hosts.reload(); toast("Host registered"); } catch (x) { toast((x as Error).message, "err"); } }
  async function rotate(h: Host) { if (!confirm(`Rotate the token of ${h.name}? The running agent will stop authenticating until reconfigured.`)) return; try { const r = await api<{ agent_token: string }>(`/api/hosts/${h.id}/rotate-token`, "POST"); setToken({ host: h.name, value: r.agent_token }); toast("Token rotated"); } catch (x) { toast((x as Error).message, "err"); } }
  return (<>
    <div className="top"><div><h1>{t("Hosts")}</h1><p>Machines running the MIFTAH agent. Each has its own token, which the server stores only as a hash.</p></div></div>
    {token && <div className="okbar" role="status"><b>Agent token for {token.host} — shown ONCE.</b> Copy it now into the agent config; it cannot be retrieved later.
      <div style={{ display: "flex", gap: 8, marginTop: 8 }}><code style={{ flex: 1, wordBreak: "break-all" }}>{token.value}</code><button className="btn sm" onClick={() => { navigator.clipboard?.writeText(token.value); toast("Copied"); }}>Copy</button><button className="btn sm" onClick={() => setToken(null)}>Done</button></div></div>}
    <div className="grid g2">
      <Panel title={t("Hosts")}>{!hosts.data ? <Skeleton /> : hosts.data.map(h => <div className="host" key={h.id}><span className={`led ${h.online ? "on" : ""}`} />
        <div style={{ flex: 1 }}><b className="mono">{h.name}</b><div style={{ color: "var(--mute)", fontSize: 12 }}>{h.tags.join(" · ") || "no tags"} · agent {h.agent_version ?? "never connected"} · last seen {fmtTime(h.last_seen)}</div></div>
        <Pill tone={h.online ? "ok" : "crit"}>{h.online ? "online" : "offline"}</Pill><button className="btn sm" onClick={() => rotate(h)}>Rotate token</button></div>)}</Panel>
      <Panel title="Register host"><div className="form"><input placeholder="hostname" value={name} onChange={e => setName(e.target.value)} /><input placeholder="tags (comma separated)" value={tags} onChange={e => setTags(e.target.value)} /><button className="btn pri" disabled={!name} onClick={reg}>Register host</button></div></Panel>
    </div></>);
}
