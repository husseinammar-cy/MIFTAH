"""REAL tests: they write into the real /etc/sudoers.d and run the real `sudo`.
Skipped (never faked) when not root or sudo/visudo are missing."""
import os
import pwd
import shutil
import subprocess
import time
import uuid

import pytest

from miftah_agent.core import Agent, Config
from miftah_common import crypto

pytestmark = pytest.mark.skipif(os.geteuid() != 0 or not shutil.which("sudo") or not os.path.exists("/usr/sbin/visudo"),
                                reason="needs root + sudo + visudo")
USER = "demo_employee"
ID_U = ["/usr/bin/id", "-u"]
TAIL = ["/usr/bin/tail", "-n", "5", "/etc/hostname"]


def sudo_as(user, *argv):
    r = subprocess.run(["sudo", "-u", user, "sudo", "-n", *argv], capture_output=True, text=True, timeout=20)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


@pytest.fixture(scope="module", autouse=True)
def linux_user():
    try:
        pwd.getpwnam(USER)
    except KeyError:
        subprocess.run(["useradd", "-m", "-s", "/bin/bash", USER], check=True)
    yield


@pytest.fixture()
def env(tmp_path):
    key = crypto.load_private_key(crypto.generate_private_pem())
    pub = tmp_path / "pub.pem"; pub.write_bytes(crypto.public_pem(key))
    cfg = Config(hostname="lab1", server_public_key=str(pub), state_dir=str(tmp_path / "state"),
                 allowed_commands=[ID_U, TAIL], allowed_users=[USER], max_minutes=30)
    agent = Agent(cfg)
    agent.log = lambda m: None
    created = []

    def grant(cmds=None, ttl=60, user=USER, host="lab1", signer=key, gid=None, **extra):
        now = int(time.time())
        p = {"type": "grant", "grant_id": gid or uuid.uuid4().hex, "host": host, "user": user, "run_as": "root",
             "commands": cmds or [ID_U], "template": "t", "requester": "omar", "approver": "sara",
             "not_before": now, "expires_at": now + ttl, "nonce": uuid.uuid4().hex, **extra}
        created.append(p["grant_id"])
        return p, crypto.sign_payload(signer, p)

    def revocation(gid, host="lab1"):
        p = {"type": "revoke", "grant_id": gid, "host": host, "reason": "test", "issued_at": int(time.time())}
        return p, crypto.sign_payload(key, p)

    yield agent, grant, revocation, key
    for gid in created:  # cleanup anything left in the real sudoers.d
        for f in (f"/etc/sudoers.d/miftah-{gid}",):
            if os.path.exists(f):
                os.unlink(f)
    for n in os.listdir("/etc/sudoers.d"):
        if n in ("rogue", "miftah-" + "e" * 32) or n.startswith("miftah-evil") or n.startswith(".miftah-tmp"):
            os.unlink(os.path.join("/etc/sudoers.d", n))


def acks(agent):
    return [(a["event"], a["detail"]) for a in agent.state["acks"]]


def test_deny_by_default_without_grant(env):
    assert sudo_as(USER, *ID_U)[0] != 0


def test_apply_grants_exactly_that_command_and_nothing_else(env):
    agent, grant, _, _ = env
    p, s = grant()
    agent.apply(p, s)
    assert acks(agent)[-1][0] == "applied"
    assert sudo_as(USER, *ID_U) == (0, "0", "")          # real root via real sudo
    assert sudo_as(USER, "/usr/bin/id")[0] != 0            # same binary, different args -> denied
    assert sudo_as(USER, "/usr/bin/id", "-u", "-n")[0] != 0
    assert sudo_as(USER, "/bin/bash", "-c", "id")[0] != 0
    assert sudo_as(USER, *TAIL)[0] != 0                    # other allow-listed cmd was not granted
    assert sudo_as("nobody", *ID_U)[0] != 0                # another user gets nothing
    mode = os.stat(f"/etc/sudoers.d/miftah-{p['grant_id']}").st_mode & 0o777
    assert mode == 0o440


def test_revoke_removes_privilege(env):
    agent, grant, revocation, _ = env
    p, s = grant(); agent.apply(p, s)
    assert sudo_as(USER, *ID_U)[0] == 0
    rp, rs = revocation(p["grant_id"]); agent.revoke(rp, rs)
    assert sudo_as(USER, *ID_U)[0] != 0
    assert not os.path.exists(f"/etc/sudoers.d/miftah-{p['grant_id']}")
    assert ("removed", "revoked: test") in acks(agent)
    p2, s2 = p, s; agent.apply(p2, s2)                      # replay of a revoked grant
    assert acks(agent)[-1][0] == "rejected" and sudo_as(USER, *ID_U)[0] != 0


def test_automatic_expiry_without_any_server(env):
    agent, grant, _, _ = env
    p, s = grant(ttl=3); agent.apply(p, s)
    assert sudo_as(USER, *ID_U)[0] == 0
    assert agent.enforce_expiry() == 0
    time.sleep(3.2)
    assert agent.enforce_expiry() == 1
    assert sudo_as(USER, *ID_U)[0] != 0
    assert any("expired" in d for e, d in acks(agent) if e == "removed")


def test_forged_signature_rejected(env):
    agent, grant, _, _ = env
    attacker = crypto.load_private_key(crypto.generate_private_pem())
    p, s = grant(signer=attacker); agent.apply(p, s)
    assert acks(agent)[-1] == ("rejected", "INVALID SIGNATURE")
    assert not os.path.exists(f"/etc/sudoers.d/miftah-{p['grant_id']}") and sudo_as(USER, *ID_U)[0] != 0


def test_modified_payload_after_signing_rejected(env):
    agent, grant, _, _ = env
    p, s = grant()
    p["commands"] = [["/usr/bin/id"]]
    agent.apply(p, s)
    assert acks(agent)[-1][1] == "INVALID SIGNATURE"


@pytest.mark.parametrize("kw,why", [
    (dict(host="another-host"), "grant is for host"),
    (dict(user="root"), "malformed grant"),
    (dict(user="nobody"), "not permitted"),
    (dict(cmds=[["/usr/bin/uptime"]]), "local allow-list"),
    (dict(ttl=3600 * 5), "exceeds local maximum"),
    (dict(ttl=-5), "expired"),
])
def test_validly_signed_but_policy_violating_grants_rejected_locally(env, kw, why):
    agent, grant, _, _ = env
    p, s = grant(**kw); agent.apply(p, s)
    ev, detail = acks(agent)[-1]
    assert ev == "rejected" and why in detail, detail
    assert not os.path.exists(f"/etc/sudoers.d/miftah-{p['grant_id']}")


def test_shell_command_signed_by_compromised_server_still_rejected(env):
    agent, grant, _, _ = env
    p, s = grant(cmds=[["/bin/bash"]]); agent.apply(p, s)
    assert acks(agent)[-1][0] == "rejected" and sudo_as(USER, "/bin/bash", "-c", "id")[0] != 0


def test_tampered_grant_file_is_detected_and_restored(env):
    agent, grant, _, _ = env
    p, s = grant(); agent.apply(p, s)
    f = f"/etc/sudoers.d/miftah-{p['grant_id']}"
    with open(f, "w") as fh:  # attacker widens the rule to everything
        fh.write(f"{USER} ALL=(ALL) NOPASSWD: ALL\n")
    os.chmod(f, 0o440)
    assert sudo_as(USER, "/bin/bash", "-c", "id -u")[0] == 0   # the attack really worked...
    d = agent.scan()
    assert d[0]["kind"] == "tampered_managed_file" and d[0].get("remediated")
    assert sudo_as(USER, "/bin/bash", "-c", "id -u")[0] != 0   # ...and is undone
    assert sudo_as(USER, *ID_U)[0] == 0                        # legitimate grant is intact
    assert agent.scan() == []


def test_rogue_miftah_file_removed(env):
    agent, *_ = env
    f = "/etc/sudoers.d/miftah-evil"
    open(f, "w").write(f"{USER} ALL=(ALL) NOPASSWD: ALL\n"); os.chmod(f, 0o440)
    d = agent.scan()
    assert d[0]["kind"] == "unknown_managed_file" and d[0]["remediated"] and not os.path.exists(f)


def test_deleted_active_grant_is_restored(env):
    agent, grant, _, _ = env
    p, s = grant(); agent.apply(p, s)
    os.unlink(f"/etc/sudoers.d/miftah-{p['grant_id']}")
    assert agent.scan()[0]["kind"] == "grant_file_missing"
    assert sudo_as(USER, *ID_U)[0] == 0


def test_unmanaged_sudoers_changes_are_reported_not_touched(env):
    agent, *_ = env
    f = "/etc/sudoers.d/rogue"
    open(f, "w").write(f"{USER} ALL=(ALL) NOPASSWD: ALL\n"); os.chmod(f, 0o440)
    d = agent.scan()
    assert [x["kind"] for x in d] == ["unauthorized_sudoers_file"] and os.path.exists(f)
    os.unlink(f)


def test_invalid_sudoers_never_reaches_disk(env, monkeypatch):
    agent, grant, _, _ = env
    import miftah_agent.core as core
    monkeypatch.setattr(core, "render_sudoers", lambda p: "this is not valid sudoers !!!\n")
    p, s = grant(); agent.apply(p, s)
    assert "visudo rejected" in acks(agent)[-1][1]
    assert not os.path.exists(f"/etc/sudoers.d/miftah-{p['grant_id']}")
    assert not [n for n in os.listdir("/etc/sudoers.d") if n.startswith(".miftah-tmp")]


def test_forged_revoke_ignored(env):
    agent, grant, _, _ = env
    p, s = grant(); agent.apply(p, s)
    attacker = crypto.load_private_key(crypto.generate_private_pem())
    rp = {"type": "revoke", "grant_id": p["grant_id"], "host": "lab1", "reason": "x", "issued_at": 1}
    agent.revoke(rp, crypto.sign_payload(attacker, rp))
    assert sudo_as(USER, *ID_U)[0] == 0   # a forged revoke must not even be able to DoS... it is simply ignored
