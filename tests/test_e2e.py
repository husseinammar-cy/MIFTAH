"""Full chain with a REAL HTTP server (uvicorn), REAL PostgreSQL, the REAL agent
code and REAL sudo:  request -> approve -> signed grant -> agent applies -> sudo
works -> revoke / expire -> sudo denied -> tamper -> drift alert."""
import os
import shutil
import socket
import subprocess
import threading
import time

import httpx
import pytest
import uvicorn
from sqlalchemy import text

from app import config
from app.db import SessionLocal, engine
from app.main import app
from app.models import Host, Policy, PrivilegeTemplate, User
from app.security import hash_password, hash_token
from miftah_agent.__main__ import make_transport
from miftah_agent.core import Agent, Config
from miftah_common import crypto

pytestmark = pytest.mark.skipif(os.geteuid() != 0 or not shutil.which("sudo"), reason="needs root + sudo")
USER, PW = "demo_employee", "Str0ng-Passw0rd!"


def sudo_ok(*argv):
    return subprocess.run(["sudo", "-u", USER, "sudo", "-n", *argv], capture_output=True, text=True)


@pytest.fixture()
def stack(clean_db, tmp_path):
    try:
        subprocess.run(["id", USER], check=True, capture_output=True)
    except subprocess.CalledProcessError:
        subprocess.run(["useradd", "-m", USER], check=True)
    with SessionLocal() as db:
        for n, r, lu in [("admin", "admin", None), ("sara", "approver", None), ("omar", "employee", USER)]:
            db.add(User(username=n, role=r, linux_username=lu, password_hash=hash_password(PW)))
        host = Host(name="lab1", tags="demo", token_hash=hash_token("mfh_e2e"))
        t = PrivilegeTemplate(key="identity-check", title="id", commands=[["/usr/bin/id", "-u"]], max_minutes=30)
        db.add_all([host, t]); db.flush()
        db.add(Policy(name="p", template_id=t.id, requester_role="employee", host_tag="demo", max_minutes=20))
        db.commit()
        ids = (host.id, t.id)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    th = threading.Thread(target=server.run, daemon=True); th.start()
    for _ in range(100):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/health").status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    pub = tmp_path / "pub.pem"; pub.write_bytes(crypto.public_pem(config.signing_key()))
    cfg = Config(hostname="lab1", server_url=f"http://127.0.0.1:{port}", token="mfh_e2e", server_public_key=str(pub),
                 state_dir=str(tmp_path / "st"), allowed_commands=[["/usr/bin/id", "-u"]], allowed_users=[USER])
    agent = Agent(cfg); agent.log = lambda m: None
    c = httpx.Client(base_url=cfg.server_url)

    def login(u):
        return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": PW}).json()["token"]}
    yield agent, make_transport(cfg), c, login, ids
    server.should_exit = True; th.join(5)
    for n in os.listdir("/etc/sudoers.d"):
        if n.startswith("miftah-"):
            os.unlink("/etc/sudoers.d/" + n)


def request_and_approve(c, login, ids, minutes=10):
    omar, sara = login("omar"), login("sara")
    rid = c.post("/api/requests", headers=omar, json={"host_id": ids[0], "template_id": ids[1], "duration_minutes": minutes,
                                                      "justification": "e2e: prove elevation works"}).json()["id"]
    assert c.post(f"/api/requests/{rid}/approve", headers=sara, json={}).status_code == 200
    return omar, sara


def test_full_lifecycle_with_revoke(stack):
    agent, transport, c, login, ids = stack
    assert sudo_ok("/usr/bin/id", "-u").returncode != 0                      # deny by default
    omar, sara = request_and_approve(c, login, ids)
    assert sudo_ok("/usr/bin/id", "-u").returncode != 0                      # approved but not yet applied
    agent.cycle(transport)                                                   # agent pulls + verifies + applies
    r = sudo_ok("/usr/bin/id", "-u"); assert (r.returncode, r.stdout.strip()) == (0, "0")
    agent.cycle(transport)                                                   # delivers 'applied' ack
    g = c.get("/api/grants", headers=omar).json()[0]
    assert g["status"] == "active" and 0 < g["remaining_seconds"] <= 600
    assert c.post(f"/api/grants/{g['id']}/revoke", headers=sara, json={"reason": "demo revoke"}).status_code == 200
    agent.cycle(transport); agent.cycle(transport)
    assert sudo_ok("/usr/bin/id", "-u").returncode != 0                      # privilege withdrawn
    assert c.get("/api/grants", headers=omar).json()[0]["status"] == "revoked"
    types = [e["type"] for e in c.get("/api/audit?limit=50", headers=login("admin")).json()]
    for t in ("request_created", "request_approved", "grant_signed", "grant_applied", "grant_revoke_issued", "grant_removed"):
        assert t in types, t
    assert c.get("/api/audit/verify", headers=login("admin")).json()["ok"]


def test_server_side_expiry_and_agent_local_expiry(stack):
    agent, transport, c, login, ids = stack
    omar, _ = request_and_approve(c, login, ids)
    agent.cycle(transport); agent.cycle(transport)
    assert sudo_ok("/usr/bin/id", "-u").returncode == 0
    with engine.begin() as conn:                         # time passes: grant is now overdue on the server
        conn.execute(text("UPDATE grants SET expires_at = now() - interval '1 second'"))
    deadline = time.time() + 12                          # background sweeper (3s) signs the revoke
    while time.time() < deadline:
        agent.cycle(transport)
        if sudo_ok("/usr/bin/id", "-u").returncode != 0:
            break
        time.sleep(0.5)
    assert sudo_ok("/usr/bin/id", "-u").returncode != 0
    agent.cycle(transport)
    assert c.get("/api/grants", headers=omar).json()[0]["status"] == "expired"


def test_offline_agent_still_expires_locally(stack):
    agent, transport, c, login, ids = stack
    request_and_approve(c, login, ids)
    agent.cycle(transport)
    gid = next(iter(agent.state["grants"]))
    agent.state["grants"][gid]["payload"]["expires_at"] = int(time.time()) - 1   # simulate time passing
    agent.enforce_expiry()                                                       # no network used at all
    assert sudo_ok("/usr/bin/id", "-u").returncode != 0


def test_tampering_surfaces_on_dashboard_as_drift(stack):
    agent, transport, c, login, ids = stack
    request_and_approve(c, login, ids)
    agent.cycle(transport)
    gid = next(iter(agent.state["grants"]))
    with open(f"/etc/sudoers.d/miftah-{gid}", "w") as f:
        f.write(f"{USER} ALL=(ALL) NOPASSWD: ALL\n")
    agent.cycle(transport)
    alerts = c.get("/api/drift", headers=login("admin")).json()
    assert alerts and alerts[0]["kind"] == "tampered_managed_file" and alerts[0]["remediated"]
    assert sudo_ok("/bin/sh", "-c", "id").returncode != 0
    ov = c.get("/api/overview", headers=login("admin")).json()
    assert ov["open_drift"] >= 1 and ov["hosts"][0]["online"] is True
