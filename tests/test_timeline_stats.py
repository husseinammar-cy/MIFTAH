from app.db import SessionLocal
from app.models import Grant
from conftest import login
from test_api import mk_request


def _approved_grant(client, world):
    rid = mk_request(client, login(client, "omar"), world, 5).json()["id"]
    assert client.post(f"/api/requests/{rid}/approve", headers=login(client, "sara"), json={}).status_code == 200
    with SessionLocal() as db:
        return db.query(Grant).one().id


def test_timeline_ordered_and_scoped(client, world):
    gid = _approved_grant(client, world)
    tl = client.get(f"/api/grants/{gid}/timeline", headers=login(client, "omar")).json()
    types = [e["type"] for e in tl]
    assert types == ["request_created", "request_approved", "grant_signed"]
    assert all(set(e) == {"ts", "type", "actor", "host", "details"} for e in tl)
    assert tl == sorted(tl, key=lambda e: e["ts"])
    # another employee cannot see it; an approver can
    assert client.get(f"/api/grants/{gid}/timeline", headers=login(client, "nolinux")).status_code == 404
    assert client.get(f"/api/grants/{gid}/timeline", headers=login(client, "sara")).status_code == 200
    assert client.get("/api/grants/doesnotexist/timeline", headers=login(client, "sara")).status_code == 404


def test_stats_permissions_and_content(client, world):
    _approved_grant(client, world)
    assert client.get("/api/stats", headers=login(client, "omar")).status_code == 403
    s = client.get("/api/stats", headers=login(client, "layla")).json()
    assert s["requests_by_status"] == {"approved": 1}
    assert s["approval_rate"] == 1.0 and s["avg_approval_seconds"] >= 0
    assert s["top_templates"][0]["key"] == "identity-check"
    assert len(s["grants_per_day"]) == 14 and s["grants_per_day"][-1]["count"] == 1
    assert s["open_drift"] == 0
