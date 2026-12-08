import os
import tempfile

# Must be set BEFORE the app is imported.
os.environ["MIFTAH_DATABASE_URL"] = os.getenv("MIFTAH_TEST_DATABASE_URL", "postgresql+psycopg2://miftah:miftah_dev@localhost/miftah_test")
os.environ["MIFTAH_BCRYPT_ROUNDS"] = "4"  # tests only; production default is 12
_tmp = tempfile.mkdtemp(prefix="miftah-test-")
os.environ["MIFTAH_DATA_DIR"] = _tmp

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import config
from app.db import SessionLocal, engine
from app.main import app
from app.models import Base, Host, Policy, PrivilegeTemplate, User
from app.security import hash_password, hash_token

PW = "Str0ng-Passw0rd!"


@pytest.fixture()
def clean_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture()
def client(clean_db):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def world(clean_db):
    """admin, approver(sara), second approver(sam), employee(omar), auditor, host, 2 templates, 1 policy."""
    with SessionLocal() as db:
        users = {}
        for name, role, lu in [("admin", "admin", None), ("sara", "approver", None), ("sam", "approver", None),
                               ("omar", "employee", "demo_employee"), ("layla", "auditor", None),
                               ("nolinux", "employee", None)]:
            u = User(username=name, role=role, linux_username=lu, password_hash=hash_password(PW))
            db.add(u); users[name] = u
        host = Host(name="srv1", tags="demo,web", token_hash=hash_token("mfh_testtoken"))
        t1 = PrivilegeTemplate(key="identity-check", title="id", commands=[["/usr/bin/id", "-u"]], max_minutes=30)
        t2 = PrivilegeTemplate(key="restart-nginx", title="nginx", commands=[["/usr/bin/systemctl", "restart", "nginx"]], max_minutes=15)
        db.add_all([host, t1, t2]); db.flush()
        db.add(Policy(name="p1", template_id=t1.id, requester_role="employee", host_tag="demo", max_minutes=20))
        db.commit()
        return {"host_id": host.id, "t1": t1.id, "t2": t2.id}


def login(client, username):
    r = client.post("/api/auth/login", json={"username": username, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
