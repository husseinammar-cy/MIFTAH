from sqlalchemy import text

from app import config, lifecycle
from app.db import SessionLocal, engine
from app.models import Grant
from miftah_common import crypto
from conftest import PW, login


def mk_request(client, h, w, minutes=10, tpl="t1"):
    return client.post("/api/requests", headers=h, json={
        "host_id": w["host_id"], "template_id": w[tpl], "duration_minutes": minutes,
        "justification": "investigating production incident #42"})


def test_unauthenticated_denied(client):
    assert client.get("/api/overview").status_code == 401
    assert client.post("/agent/sync", json={"hostname": "x"}).status_code == 401


def test_deny_by_default_no_policy(client, world):
    h = login(client, "omar")
    r = mk_request(client, h, world, tpl="t2")  # no policy for restart-nginx
    assert r.status_code == 403 and "deny by default" in r.json()["detail"]


def test_duration_cap_enforced(client, world):
    h = login(client, "omar")
    assert mk_request(client, h, world, minutes=21).status_code == 403   # policy cap 20
    assert mk_request(client, h, world, minutes=20).status_code == 201


def test_user_without_linux_account_denied(client, world):
    assert mk_request(client, login(client, "nolinux"), world).status_code == 403


def test_self_approval_blocked_and_audited(client, world):
    # sara is an approver but her role has no policy as requester -> give her one via admin
    adm = login(client, "admin")
    client.post("/api/policies", headers=adm, json={"name": "approvers may too", "template_id": world["t1"],
                "requester_role": "approver", "host_tag": "demo", "max_minutes": 10})
    # sara has no linux user: map one
    uid = [u for u in client.get("/api/users", headers=adm).json() if u["username"] == "sara"][0]["id"]
    client.patch(f"/api/users/{uid}", headers=adm, json={"linux_username": "sara_lx"})
    sara = login(client, "sara")
    rid = mk_request(client, sara, world, 5).json()["id"]
    r = client.post(f"/api/requests/{rid}/approve", headers=sara, json={})
    assert r.status_code == 403 and "self-approval" in r.json()["detail"]
    ev = client.get("/api/audit?event_type=self_approval_blocked", headers=adm).json()
    assert ev and ev[0]["severity"] == "critical"
    # a different approver can approve
    assert client.post(f"/api/requests/{rid}/approve", headers=login(client, "sam"), json={}).status_code == 200


def test_employee_cannot_approve_or_see_audit(client, world):
    omar = login(client, "omar")
    rid = mk_request(client, omar, world).json()["id"]
    assert client.post(f"/api/requests/{rid}/approve", headers=omar, json={}).status_code == 403
    assert client.get("/api/audit", headers=omar).status_code == 403
    assert client.post("/api/templates", headers=omar, json={}).status_code in (403, 422)


def test_approval_creates_verifiable_signed_grant(client, world):
    rid = mk_request(client, login(client, "omar"), world, 10).json()["id"]
    assert client.post(f"/api/requests/{rid}/approve", headers=login(client, "sara"), json={"duration_minutes": 5}).status_code == 200
    with SessionLocal() as db:
        g = db.query(Grant).one()
        pub = crypto.load_public_key(crypto.public_pem(config.signing_key()))
        assert crypto.verify_payload(pub, g.payload, g.signature)
        assert g.payload["user"] == "demo_employee" and g.payload["host"] == "srv1"
        assert g.payload["commands"] == [["/usr/bin/id", "-u"]]
        assert g.payload["expires_at"] - g.payload["not_before"] in (299, 300, 301)
        assert g.payload["approver"] == "sara" and g.status == "pending_apply"


def test_approver_cannot_extend_duration(client, world):
    rid = mk_request(client, login(client, "omar"), world, 5).json()["id"]
    r = client.post(f"/api/requests/{rid}/approve", headers=login(client, "sara"), json={"duration_minutes": 20})
    assert r.status_code == 422


def test_cannot_double_decide_or_duplicate(client, world):
    omar = login(client, "omar")
    rid = mk_request(client, omar, world).json()["id"]
    assert mk_request(client, omar, world).status_code == 409
    sara = login(client, "sara")
    assert client.post(f"/api/requests/{rid}/approve", headers=sara, json={}).status_code == 200
    assert client.post(f"/api/requests/{rid}/approve", headers=sara, json={}).status_code == 409


def test_blanket_policies_and_dangerous_templates_forbidden(client, world):
    adm = login(client, "admin")
    for sel in ("*", "", "all"):
        r = client.post("/api/policies", headers=adm, json={"name": "x", "template_id": world["t1"],
                        "requester_role": "employee", "host_tag": sel})
        assert r.status_code == 422
    for cmd in (["/bin/bash"], ["ALL"], ["/usr/bin/id", "*"], ["/usr/bin/python3", "-c", "x"]):
        r = client.post("/api/templates", headers=adm, json={"key": "evil", "title": "evil", "commands": [cmd]})
        assert r.status_code == 422, cmd


def test_audit_chain_verifies_then_detects_tampering(client, world):
    rid = mk_request(client, login(client, "omar"), world).json()["id"]
    client.post(f"/api/requests/{rid}/approve", headers=login(client, "sara"), json={})
    adm = login(client, "admin")
    v = client.get("/api/audit/verify", headers=adm).json()
    assert v["ok"] and v["count"] >= 4
    with engine.begin() as c:   # an attacker with DB access rewrites history
        c.execute(text("UPDATE audit_events SET actor='nobody' WHERE event_type='request_approved'"))
    v = client.get("/api/audit/verify", headers=adm).json()
    assert not v["ok"] and v["broken_at"] is not None


def test_revoke_and_expiry_issue_signed_revocations(client, world):
    omar = login(client, "omar")
    rid = mk_request(client, omar, world).json()["id"]
    client.post(f"/api/requests/{rid}/approve", headers=login(client, "sara"), json={})
    gid = client.get("/api/grants", headers=omar).json()[0]["id"]
    assert client.post(f"/api/grants/{gid}/revoke", headers=login(client, "sam"), json={"reason": "done"}).status_code == 200
    with SessionLocal() as db:
        g = db.get(Grant, gid)
        pub = crypto.load_public_key(crypto.public_pem(config.signing_key()))
        assert g.status == "revoke_pending" and crypto.verify_payload(pub, g.revoke_payload, g.revoke_signature)
    with engine.begin() as c:   # agent confirmed removal of the first grant
        c.execute(text("UPDATE grants SET status='revoked'"))
    # expiry sweep
    rid = mk_request(client, omar, world, 1).json()["id"]
    client.post(f"/api/requests/{rid}/approve", headers=login(client, "sara"), json={})
    with engine.begin() as c:
        c.execute(text("UPDATE grants SET expires_at = now() - interval '1 second' WHERE status='pending_apply'"))
    with SessionLocal() as db:
        assert lifecycle.sweep(db)["grants_expired"] == 1
        assert {g.revoke_reason for g in db.query(Grant)} == {"done", "expired"}


def test_agent_endpoint_auth_and_hostname_binding(client, world):
    ok = {"Authorization": "Bearer mfh_testtoken"}
    assert client.post("/agent/sync", headers={"Authorization": "Bearer nope"}, json={"hostname": "srv1"}).status_code == 401
    assert client.post("/agent/sync", headers=ok, json={"hostname": "other-host"}).status_code == 403
    r = client.post("/agent/sync", headers=ok, json={"hostname": "srv1"})
    assert r.status_code == 200 and r.json()["apply"] == []


def test_drift_report_creates_alert(client, world):
    ok = {"Authorization": "Bearer mfh_testtoken"}
    d = {"kind": "unknown_managed_file", "file": "miftah-evil", "severity": "critical", "remediated": True, "detail": "x"}
    client.post("/agent/sync", headers=ok, json={"hostname": "srv1", "drift": [d]})
    client.post("/agent/sync", headers=ok, json={"hostname": "srv1", "drift": [d]})
    al = client.get("/api/drift", headers=login(client, "layla")).json()
    assert len(al) == 1 and al[0]["count"] == 2 and al[0]["severity"] == "critical"


def test_unknown_grant_reported_by_agent_is_drift(client, world):
    ok = {"Authorization": "Bearer mfh_testtoken"}
    client.post("/agent/sync", headers=ok, json={"hostname": "srv1", "applied_grants": ["f" * 32]})
    al = client.get("/api/drift", headers=login(client, "admin")).json()
    assert al[0]["kind"] == "unknown_grant_on_host"


def test_login_lockout(client, world):
    for _ in range(5):
        assert client.post("/api/auth/login", json={"username": "omar", "password": "bad"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "omar", "password": PW}).status_code == 423


def test_role_comes_from_db_not_token(client, world):
    omar = login(client, "omar")
    adm = login(client, "admin")
    uid = [u for u in client.get("/api/users", headers=adm).json() if u["username"] == "omar"][0]["id"]
    client.patch(f"/api/users/{uid}", headers=adm, json={"active": False})
    assert client.get("/api/me", headers=omar).status_code == 401
