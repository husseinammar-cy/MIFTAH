import { FormEvent, useState } from "react";
import { api } from "../api";
import { useApp } from "../ctx";
import { Empty, Panel, Skeleton, usePoll } from "../components/ui";
import type { Department, Template, User } from "../types";

export default function Departments() {
  const { t, toast } = useApp();
  const deps = usePoll(() => api<Department[]>("/api/departments"), 5000), users = usePoll(() => api<User[]>("/api/users"), 8000), tpls = usePoll(() => api<Template[]>("/api/templates"), 8000);
  const [name, setName] = useState(""), [desc, setDesc] = useState("");
  async function add(e: FormEvent) { e.preventDefault(); try { await api("/api/departments", "POST", { name, description: desc }); toast("Department created"); setName(""); setDesc(""); deps.reload(); } catch (x) { toast((x as Error).message, "err"); } }
  return (<>
    <div className="top"><div><h1>{t("Departments")}</h1><p>A privilege template restricted to departments can only be requested by their members. No departments on a template = open to all.</p></div></div>
    <div className="grid g2">
      <Panel title={t("Departments")}>{!deps.data ? <Skeleton /> : !deps.data.length ? <Empty>None yet.</Empty> : deps.data.map(d => {
        const members = users.data?.filter(u => u.department?.id === d.id).length ?? 0, cmds = tpls.data?.filter(x => x.departments.some(y => y.id === d.id)).length ?? 0;
        return <div className="host" key={d.id}><div style={{ flex: 1 }}><b>{d.name}</b><div style={{ color: "var(--mute)", fontSize: 12 }}>{d.description || "—"}</div></div><span className="pill mute">{members} users</span><span className="pill brass">{cmds} restricted cmds</span></div>; })}</Panel>
      <Panel title="Create department"><form className="form" onSubmit={add}><input placeholder="name" value={name} onChange={e => setName(e.target.value)} /><input placeholder="description" value={desc} onChange={e => setDesc(e.target.value)} /><button className="btn pri" disabled={name.trim().length < 2}>Create</button></form></Panel>
    </div></>);
}
