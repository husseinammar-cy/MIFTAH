"""Demo data. Usage:  python -m app.seed --host $(hostname) [--linux-user NAME]
Each demo employee has their own Linux account (omar, ali, noor, zainab); --linux-user maps all of them to one account."""
import argparse
import json
import os
import socket

from sqlalchemy import select

from . import audit
from .db import SessionLocal, engine
from .models import Base, Department, Host, Policy, PrivilegeTemplate, User
from .security import hash_password, hash_token, new_host_token

DEMO_PASSWORD = "Miftah#Demo2026"
SYS, NET, WEB, REG = "System Admin", "Network Admin", "Web Admin", "Regular Employee"
DEPARTMENTS = [(SYS, "Servers, accounts and OS maintenance"), (NET, "Networking and firewall"),
               (WEB, "Web servers and applications"), (REG, "General staff, basic read-only checks")]
# (username, full name, role, linux account?, department)
USERS = [("admin", "System Administrator", "admin", None, SYS),
         ("sara", "Sara Karim (Approver)", "approver", None, SYS),
         ("omar", "Omar Hassan (Web Admin)", "employee", "omar", WEB),
         ("ali", "Ali Saleh (Network Admin)", "employee", "ali", NET),
         ("noor", "Noor Fares (System Admin)", "employee", "noor", SYS),
         ("zainab", "Zainab Rahim (Regular Employee)", "employee", "zainab", REG),
         ("layla", "Layla Nasser (Auditor)", "auditor", None, None)]
LINUX_USERS = [lu for _, _, _, lu, _ in USERS if lu]
ALL: list[str] = []  # no department restriction = allowed for everybody
# (key, title, description, commands, risk, max minutes, departments)
TEMPLATES = [
    ("identity-check", "Prove elevation (id -u)", "Runs `id -u` as root - harmless proof that the grant is real.",
     [["/usr/bin/id", "-u"]], "low", 30, ALL),
    ("disk-usage", "Disk usage", "Show free and used disk space.", [["/usr/bin/df", "-h"]], "low", 30, ALL),
    ("memory-usage", "Memory usage", "Show memory consumption in MB.", [["/usr/bin/free", "-m"]], "low", 30, ALL),
    ("system-uptime", "System uptime & load", "Show uptime and load average.", [["/usr/bin/uptime"]], "low", 30, ALL),
    ("read-auth-log", "Read auth log (last 50)", "Read-only view of authentication events.",
     [["/usr/bin/tail", "-n", "50", "/var/log/auth.log"]], "medium", 30, [SYS]),
    ("list-users-sessions", "Logged-in sessions", "Who is logged in right now.", [["/usr/bin/who", "-a"]], "low", 30, [SYS]),
    ("network-sockets", "Listening sockets", "Open TCP/UDP listeners and their processes.",
     [["/usr/bin/ss", "-tulpn"]], "low", 30, [NET, SYS]),
    ("ip-config", "Network interfaces", "Show interface addresses.", [["/usr/sbin/ip", "addr", "show"]], "low", 30, [NET]),
    ("routing-table", "Routing table", "Show the routing table.", [["/usr/sbin/ip", "route", "show"]], "low", 30, [NET]),
    ("firewall-status", "Firewall status", "Verbose ufw status.", [["/usr/sbin/ufw", "status", "verbose"]], "medium", 20, [NET]),
    ("restart-nginx", "Restart nginx", "Restart the web server during an incident.",
     [["/usr/bin/systemctl", "restart", "nginx"]], "medium", 15, [WEB]),
    ("reload-nginx", "Reload nginx config", "Reload nginx without dropping connections.",
     [["/usr/bin/systemctl", "reload", "nginx"]], "medium", 15, [WEB]),
    ("nginx-status", "Nginx status", "systemd status of nginx.",
     [["/usr/bin/systemctl", "--no-pager", "status", "nginx"]], "low", 30, [WEB]),
    ("nginx-error-log", "Nginx error log (last 50)", "Read the tail of the nginx error log.",
     [["/usr/bin/tail", "-n", "50", "/var/log/nginx/error.log"]], "low", 30, [WEB]),
    ("nginx-config-test", "Test nginx config", "Run `nginx -t`.", [["/usr/sbin/nginx", "-t"]], "low", 20, [WEB]),
    ("restart-ssh", "Restart SSH service", "Restart sshd (can cut sessions).",
     [["/usr/bin/systemctl", "restart", "ssh"]], "high", 10, [SYS]),
    ("apt-update", "Refresh package lists", "Run apt-get update.", [["/usr/bin/apt-get", "update"]], "high", 10, [SYS]),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=socket.gethostname())
    ap.add_argument("--tags", default="demo,web")
    ap.add_argument("--linux-user", default=None, help="map every demo employee to this one Linux account")
    ap.add_argument("--agent-config", help="write an agent.json here")
    ap.add_argument("--pubkey-path", default="/etc/miftah/server_public.pem")
    ap.add_argument("--pubkey-out", help="write the server Ed25519 public key (PEM) here")
    ap.add_argument("--server-url", default="http://127.0.0.1:8000")
    a = ap.parse_args()
    Base.metadata.create_all(engine)
    if a.pubkey_out:
        from .signing import public_key_pem
        open(a.pubkey_out, "wb").write(public_key_pem())
    token = None
    with SessionLocal() as db:
        deps = {}
        for dn, dd in DEPARTMENTS:
            d = db.scalars(select(Department).where(Department.name == dn)).first()
            if not d:
                d = Department(name=dn, description=dd)
                db.add(d)
            deps[dn] = d
        db.flush()
        for u, n, r, lu, dep in USERS:
            existing = db.scalars(select(User).where(User.username == u)).first()
            if not existing:
                db.add(User(username=u, full_name=n, role=r, password_hash=hash_password(DEMO_PASSWORD),
                            linux_username=(a.linux_user or lu) if lu else None, department_id=deps[dep].id if dep else None))
            else:
                if existing.department_id is None and dep:
                    existing.department_id = deps[dep].id
                # upgrade older demo databases where every employee shared "demo_employee"
                if lu and existing.linux_username == "demo_employee" and (a.linux_user or lu) != "demo_employee":
                    existing.linux_username = a.linux_user or lu
        db.flush()
        tpls = {}
        for key, title, desc, cmds, risk, mx, dnames in TEMPLATES:
            t = db.scalars(select(PrivilegeTemplate).where(PrivilegeTemplate.key == key)).first()
            if not t:
                t = PrivilegeTemplate(key=key, title=title, description=desc, commands=cmds, risk=risk, max_minutes=mx,
                                      departments=[deps[x] for x in dnames])
                db.add(t)
            tpls[key] = t
            for c in cmds:
                if not os.path.exists(c[0]):
                    print(f"WARNING: {c[0]} not found on this machine - the agent will reject '{key}' here")
        db.flush()
        for key, t in tpls.items():
            if not db.scalars(select(Policy).where(Policy.template_id == t.id)).first():
                db.add(Policy(name=f"employees may request {key} on demo hosts", template_id=t.id,
                              requester_role="employee", host_tag="demo", max_minutes=min(30, t.max_minutes)))
        if not db.scalars(select(Host).where(Host.name == a.host)).first():
            token = new_host_token()
            db.add(Host(name=a.host, tags=a.tags, token_hash=hash_token(token)))
        audit.record(db, "seed_completed", actor="seed")
        db.commit()
    print(f"seeded. demo password for all users: {DEMO_PASSWORD}")
    if token and a.agent_config:
        cfg = {"hostname": a.host, "server_url": a.server_url, "token": token, "server_public_key": a.pubkey_path,
               "max_minutes": 60, "allowed_commands": [c for t in TEMPLATES for c in t[3]],
               "allowed_users": [a.linux_user] if a.linux_user else LINUX_USERS}
        with open(a.agent_config, "w") as f:
            json.dump(cfg, f, indent=2)
        print("agent config written to", a.agent_config)
    elif token:
        print("host token (shown once):", token)


if __name__ == "__main__":
    main()
