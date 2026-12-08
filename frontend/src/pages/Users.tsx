import { FormEvent, useState } from "react";
import { api } from "../api";
import { useApp } from "../ctx";
import { Empty, Panel, Pill, Skeleton, usePoll } from "../components/ui";
import type { Department, Role, User } from "../types";

const ROLES: Role[] = ["employee", "approver", "admin", "auditor"];

export default function Users({ meId }: { meId: number }) {
  const { t, toast } = useApp();
  const users = usePoll(() => api<User[]>("/api/users"), 5000), deps = usePoll(() => api<Department[]>("/api/departments"), 10000);
  const blank = { username: "", full_name: "", password: "", role: "employee" as Role, linux_username: "", department_id: "" };
  const [f, setF] = useState(blank);
  const [edit, setEdit] = useState<number | null>(null), [e, setE] = useState({ role: "employee" as Role, department_id: "", linux_username: "" });
  async function run(fn: () => Promise<unknown>, ok: string) { try { await fn(); toast(ok); users.reload(); } catch (x) { toast((x as Error).message, "err"); } }
  const create = (ev: FormEvent) => { ev.preventDefault(); run(async () => { await api("/api/users", "POST", { username: f.username, full_name: f.full_name, password: f.password, role: f.role, linux_username: f.linux_username || null, department_id: f.department_id ? Number(f.department_id) : null }); setF(blank); }, "User created"); };
  const save = (u: User) => run(async () => { await api(`/api/users/${u.id}`, "PATCH", { role: e.role, linux_username: e.linux_username || undefined, department_id: e.department_id ? Number(e.department_id) : undefined }); setEdit(null); }, "User updated");
  return (<>
    <div className="top"><div><h1>{t("Users")}</h1><p>Accounts, roles, departments and the Linux account each employee is mapped to.</p></div></div>
    <div className="grid g2">
      <Panel title={t("Users")}>{!users.data ? <Skeleton /> : users.data.map(u => <div className="host" key={u.id} style={{ alignItems: "start", opacity: u.active ? 1 : .5 }}>
        <div style={{ flex: 1 }}><b>{u.full_name || u.username}</b> <span className="mono" style={{ color: "var(--mute)" }}>{u.username}</span>
          {edit === u.id ? <div className="form" style={{ marginTop: 8 }}><div className="row">
            <select value={e.role} onChange={x => setE({ ...e, role: x.target.value as Role })}>{ROLES.map(r => <option key={r}>{r}</option>)}</select>
            <select value={e.department_id} onChange={x => setE({ ...e, department_id: x.target.value })}><option value="">{t("Department")}…</option>{deps.data?.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}</select></div>
            <input placeholder="linux username" value={e.linux_username} onChange={x => setE({ ...e, linux_username: x.target.value })} />
            <div style={{ display: "flex", gap: 8 }}><button className="btn pri sm" onClick={() => save(u)}>Save</button><button className="btn sm" onClick={() => setEdit(null)}>{t("Cancel")}</button></div></div> :
            <div style={{ color: "var(--mute)", fontSize: 12 }}><Pill tone="brass">{u.role}</Pill> {u.department?.name ?? "no department"} · linux: <span className="mono">{u.linux_username ?? "—"}</span></div>}</div>
        {edit !== u.id && <div style={{ display: "flex", gap: 6 }}><button className="btn sm" onClick={() => { setEdit(u.id); setE({ role: u.role, department_id: String(u.department?.id ?? ""), linux_username: u.linux_username ?? "" }); }}>Edit</button>
          {u.id !== meId && <button className={`btn sm ${u.active ? "dng" : ""}`} onClick={() => run(() => api(`/api/users/${u.id}`, "PATCH", { active: !u.active }), u.active ? "User disabled" : "User enabled")}>{u.active ? "Disable" : "Enable"}</button>}</div>}</div>)}</Panel>
      <Panel title="Create user"><form className="form" onSubmit={create}>
        <div className="row"><input placeholder="username" value={f.username} onChange={x => setF({ ...f, username: x.target.value })} /><input placeholder="full name" value={f.full_name} onChange={x => setF({ ...f, full_name: x.target.value })} /></div>
        <input type="password" placeholder="password (min 10 characters)" value={f.password} onChange={x => setF({ ...f, password: x.target.value })} />
        <div className="row"><select value={f.role} onChange={x => setF({ ...f, role: x.target.value as Role })}>{ROLES.map(r => <option key={r}>{r}</option>)}</select>
          <select value={f.department_id} onChange={x => setF({ ...f, department_id: x.target.value })}><option value="">{t("Department")}…</option>{deps.data?.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}</select></div>
        <input placeholder="linux username (e.g. omar)" value={f.linux_username} onChange={x => setF({ ...f, linux_username: x.target.value })} />
        <button className="btn pri" disabled={f.username.length < 3 || f.password.length < 10}>Create user</button></form>
        {!deps.data?.length && <Empty>No departments yet — create them first.</Empty>}</Panel>
    </div></>);
}
