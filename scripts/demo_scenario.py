#!/usr/bin/env python3
"""MIFTAH narrated terminal demo. Run as root on the machine where the backend and the agent are running.
Every step is REAL: real HTTP API, real /etc/sudoers.d file, real `sudo`.  Press Enter between steps.

    sudo python3 scripts/demo_scenario.py              # grant for 2 minutes, then show automatic expiry
    sudo python3 scripts/demo_scenario.py --revoke     # revoke instead of waiting for expiry
    sudo python3 scripts/demo_scenario.py --auto       # no pauses (CI / rehearsal)
"""
import argparse
import os
import subprocess
import sys
import time

import httpx

PW = "Miftah#Demo2026"
DIM, G, R, Y, C, B, X = "\033[2m", "\033[92m", "\033[91m", "\033[93m", "\033[96m", "\033[1m", "\033[0m"
AUTO = False
N = 0


def pause(msg="press Enter to continue"):
    if not AUTO and sys.stdin.isatty():
        input(f"\n  {DIM}⏎ {msg}…{X}")
    else:
        time.sleep(0.8)


def step(title, say):
    global N
    N += 1
    print(f"\n{B}{Y}━━ Step {N}: {title} ━━{X}\n  {C}{say}{X}")


def ok(t): print(f"  {G}✔ {t}{X}")
def bad(t): print(f"  {R}✘ {t}{X}")
def show(cmd): print(f"  {DIM}${X} {B}{cmd}{X}")


def run_as(user, *argv):
    show(f"sudo -u {user} sudo -n {' '.join(argv)}")
    r = subprocess.run(["sudo", "-u", user, "sudo", "-n", *argv], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def wait_for(pred, secs, tick=0.5):
    t0 = time.time()
    while time.time() - t0 < secs:
        if pred():
            return True
        time.sleep(tick)
    return False


def main():
    global AUTO
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="http://127.0.0.1:8000")
    ap.add_argument("--user", default="omar", help="linux account mapped to the employee")
    ap.add_argument("--employee", default="omar"); ap.add_argument("--approver", default="sara")
    ap.add_argument("--minutes", type=int, default=2)
    ap.add_argument("--revoke", action="store_true", help="revoke manually instead of waiting for expiry")
    ap.add_argument("--auto", action="store_true", help="do not wait for Enter")
    a = ap.parse_args(); AUTO = a.auto
    if os.geteuid() != 0:
        sys.exit("run as root: the demo runs `sudo -u <employee>` and reads /etc/sudoers.d")
    c = httpx.Client(base_url=a.server, timeout=15)
    tok = lambda u: {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": PW}).json()["token"]}
    emp, appr, adm = tok(a.employee), tok(a.approver), tok("admin")
    host = c.get("/api/hosts", headers=emp).json()[0]
    tpl = next(t for t in c.get("/api/templates", headers=emp).json() if t["key"] == "identity-check")
    cmd = " ".join(tpl["commands"][0])
    print(f"\n{B}MIFTAH — Verified Just-In-Time Access · live demo · by Hussein Ammar{X}")
    print(f"  server {a.server} · host {host['name']} · employee {a.employee} → linux '{a.user}' · approver {a.approver}")
    pause("press Enter to start")

    step("Before: no standing privilege", "Deny by default — the employee cannot run anything as root.")
    code, _ = run_as(a.user, "/usr/bin/id", "-u")
    (ok if code else bad)(f"exit {code} → DENIED" if code else "unexpectedly allowed!")
    print(f"  {DIM}$ ls /etc/sudoers.d/ | grep miftah{X}  → {[f for f in os.listdir('/etc/sudoers.d') if f.startswith('miftah-')] or 'nothing'}")
    pause()

    step(f"{a.employee} requests 'identity-check' for {a.minutes} minutes", f"One exact command ({cmd}), one host, a limited time, with a justification.")
    r = c.post("/api/requests", headers=emp, json={"host_id": host["id"], "template_id": tpl["id"], "duration_minutes": a.minutes,
                                                   "justification": "Live demo: prove the grant works on this host"})
    if r.status_code != 201:
        bad(f"HTTP {r.status_code}: {r.json().get('detail')}"); sys.exit(1)
    rid = r.json()["id"]; ok(f"request #{rid} is pending approval")
    r2 = c.post(f"/api/requests/{rid}/approve", headers=emp, json={})
    ok(f"the employee trying to approve it himself → HTTP {r2.status_code}") if r2.status_code == 403 else bad(r2.text)
    pause()

    step(f"{a.approver} approves", "Approving makes the server sign a time-boxed delegation with its Ed25519 private key.")
    r = c.post(f"/api/requests/{rid}/approve", headers=appr, json={})
    if r.status_code != 200:
        bad(r.text); sys.exit(1)
    ok(f"approved by {a.approver}")
    pause()

    step("The signed delegation", "This is exactly what the agent will receive. Nothing else can create a grant.")
    g = next(x for x in c.get("/api/grants", headers=adm).json() if x["request_id"] == rid)
    tl = c.get(f"/api/grants/{g['id']}/timeline", headers=adm).json()
    sig = next((e["details"].get("signature", "") for e in tl if e["type"] == "grant_signed"), "")
    for k, v in (("grant_id", g["id"]), ("user", g["linux_username"]), ("host", g["host"]), ("commands", g["commands"]),
                 ("approver", g["approver"]), ("expires_at", g["expires_at"]), ("signature (prefix)", sig)):
        print(f"  {C}{k:>20}{X}  {v}")
    pause()

    step("Agent sync", "The Linux agent polls, verifies the signature AND its local allow-list, then writes a restricted sudoers rule.")
    print("  waiting for the agent …")
    path = f"/etc/sudoers.d/miftah-{g['id']}"
    if not wait_for(lambda: os.path.exists(path), 40):
        bad("the agent did not apply the grant — is it running? (see /tmp/miftah-demo/agent.log)"); sys.exit(1)
    ok(f"created {path}")
    print("  " + open(path).read().strip().replace("\n", "\n  "))
    pause()

    step("The privilege is real — and exactly as narrow as granted", "Same command now returns 0 (root); anything else is still denied.")
    wait_for(lambda: run_as(a.user, *tpl["commands"][0])[0] == 0, 10)
    code, out = run_as(a.user, *tpl["commands"][0])
    (ok if code == 0 and out == "0" else bad)(f"prints {out!r} → running as root")
    for argv in (["/usr/bin/id"], ["/bin/bash", "-c", "id"], ["/usr/bin/cat", "/etc/shadow"]):
        code, _ = run_as(a.user, *argv); (ok if code else bad)(f"{' '.join(argv)} → denied (exit {code})")
    pause()

    if a.revoke:
        step("Revoke", "An approver can pull the key back at any moment; the revocation is signed too.")
        c.post(f"/api/grants/{g['id']}/revoke", headers=appr, json={"reason": "demo: finished"})
    else:
        step(f"Automatic expiry (waiting up to {a.minutes} min)", "Nobody revokes anything — the agent removes the rule when the time is up.")
        t0 = time.time()
        wait_for(lambda: not os.path.exists(path), a.minutes * 60 + 60, 1)
        print(f"  expired after {int(time.time() - t0)} s")
    wait_for(lambda: not os.path.exists(path), 40)
    (ok if not os.path.exists(path) else bad)(f"{path} {'removed' if not os.path.exists(path) else 'STILL EXISTS'}")
    code, _ = run_as(a.user, *tpl["commands"][0])
    (ok if code else bad)(f"same command again → exit {code} DENIED")
    time.sleep(6)
    pause()

    step("Tamper-evident audit trail", "Every step above is a hash-chained ledger entry.")
    v = c.get("/api/audit/verify", headers=adm).json()
    (ok if v["ok"] else bad)(f"chain {'intact' if v['ok'] else 'BROKEN at #' + str(v['broken_at'])} — {v['count']} events, head {v['head'][:16]}…")
    for e in c.get("/api/grants/%s/timeline" % g["id"], headers=adm).json():
        print(f"  {time.strftime('%H:%M:%S', time.localtime(e['ts']))}  {e['type']:22} {e['actor']}")
    print(f"\n{B}{G}Demo complete.{X}  Open the UI → Grant history → click the grant to see the same timeline.\n")


if __name__ == "__main__":
    main()
