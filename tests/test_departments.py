from app.seed import TEMPLATES
from miftah_common.sudoers import validate_argv
from conftest import login
from test_api import mk_request


def _setup(client, world):
    """two departments; omar in Web, restricted template t1 allowed only for Web (+ a policy exists for employees)."""
    adm = login(client, "admin")
    web = client.post("/api/departments", headers=adm, json={"name": "Web Admin"}).json()
    net = client.post("/api/departments", headers=adm, json={"name": "Network Admin"}).json()
    users = {u["username"]: u["id"] for u in client.get("/api/users", headers=adm).json()}
    assert client.patch(f"/api/users/{users['omar']}", headers=adm, json={"department_id": web["id"]}).status_code == 200
    return adm, web, net, users


def _restrict(client, adm, world, dept_ids):
    r = client.post("/api/templates", headers=adm, json={
        "key": "dept-tpl", "title": "dept test", "commands": [["/usr/bin/uptime"]], "max_minutes": 30,
        "department_ids": dept_ids})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    client.post("/api/policies", headers=adm, json={"name": "emp", "template_id": tid, "requester_role": "employee",
                                                    "host_tag": "demo", "max_minutes": 20})
    return r.json(), tid


def _req(client, h, world, tid):
    return client.post("/api/requests", headers=h, json={"host_id": world["host_id"], "template_id": tid,
                       "duration_minutes": 5, "justification": "needed for incident handling"})


def test_allowed_department_gets_201(client, world):
    adm, web, net, _ = _setup(client, world)
    tpl, tid = _restrict(client, adm, world, [web["id"]])
    assert [d["name"] for d in tpl["departments"]] == ["Web Admin"]
    assert _req(client, login(client, "omar"), world, tid).status_code == 201


def test_other_department_gets_403(client, world):
    adm, web, net, _ = _setup(client, world)
    _, tid = _restrict(client, adm, world, [net["id"]])
    r = _req(client, login(client, "omar"), world, tid)
    assert r.status_code == 403 and "department is not allowed" in r.json()["detail"]


def test_user_without_department_denied_on_restricted_template(client, world):
    adm, web, net, _ = _setup(client, world)
    _, tid = _restrict(client, adm, world, [web["id"]])
    uid = [u for u in client.get("/api/users", headers=adm).json() if u["username"] == "nolinux"][0]["id"]
    client.patch(f"/api/users/{uid}", headers=adm, json={"linux_username": "x_user"})
    assert _req(client, login(client, "nolinux"), world, tid).status_code == 403


def test_template_without_departments_open_to_all(client, world):
    adm, *_ = _setup(client, world)
    _, tid = _restrict(client, adm, world, [])
    assert _req(client, login(client, "omar"), world, tid).status_code == 201


def test_department_endpoints_permissions(client, world):
    omar = login(client, "omar")
    assert client.post("/api/departments", headers=omar, json={"name": "Hackers"}).status_code == 403
    adm = login(client, "admin")
    assert client.post("/api/departments", headers=adm, json={"name": "Ops"}).status_code == 201
    assert client.post("/api/departments", headers=adm, json={"name": "Ops"}).status_code == 409
    assert [d["name"] for d in client.get("/api/departments", headers=omar).json()] == ["Ops"]
    me = client.get("/api/me", headers=omar).json()["user"]
    assert me["department"] is None


def test_unknown_department_rejected(client, world):
    adm = login(client, "admin")
    r = client.post("/api/templates", headers=adm, json={"key": "bad-dep", "title": "x", "commands": [["/usr/bin/id"]],
                                                         "department_ids": [999]})
    assert r.status_code == 422


def test_seed_catalog_is_valid():
    keys = [t[0] for t in TEMPLATES]
    assert len(keys) == len(set(keys)) == 17
    for t in TEMPLATES:
        for argv in t[3]:
            validate_argv(argv)


def test_employee_catalog_hides_restricted_commands(client, world):
    adm, web, net, _ = _setup(client, world)
    _restrict(client, adm, world, [net["id"]])          # network-only command
    names = lambda h: [t["key"] for t in client.get("/api/templates", headers=h).json()]
    assert "dept-tpl" not in names(login(client, "omar"))        # Web Admin employee: not even listed
    assert "dept-tpl" in names(adm)                               # admin sees everything
    assert "dept-tpl" in names(login(client, "sara"))             # approver sees everything
    pol = client.get("/api/policies", headers=login(client, "omar")).json()
    assert all(p["name"] != "emp" for p in pol)
