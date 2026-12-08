from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from miftah_common.sudoers import ValidationError, validate_hostname
from .. import audit, config
from ..db import get_db
from ..models import Host, User, now
from ..schemas import HostIn
from ..security import current_user, hash_token, new_host_token, require

router = APIRouter(prefix="/api", tags=["hosts"])


def host_view(h: Host) -> dict:
    online = bool(h.last_seen and now() - h.last_seen < timedelta(seconds=config.HOST_ONLINE_WINDOW))
    return {"id": h.id, "name": h.name, "tags": [t for t in h.tags.split(",") if t], "online": online,
            "last_seen": h.last_seen, "agent_version": h.agent_version, "active": h.active,
            "reported_grants": h.reported_grants or []}


@router.get("/hosts")
def hosts(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [host_view(h) for h in db.scalars(select(Host).order_by(Host.id))]


@router.post("/hosts", status_code=201)
def register_host(body: HostIn, db: Session = Depends(get_db), admin: User = Depends(require("host:write"))):
    try:
        validate_hostname(body.name)
    except ValidationError as e:
        raise HTTPException(422, str(e))
    if db.scalars(select(Host).where(Host.name == body.name)).first():
        raise HTTPException(409, "host exists")
    token = new_host_token()
    h = Host(name=body.name, tags=",".join(t.strip() for t in body.tags.split(",") if t.strip()),
             token_hash=hash_token(token))
    db.add(h)
    audit.record(db, "host_registered", actor=admin.username, host=h.name)
    db.commit()
    return {**host_view(h), "agent_token": token, "note": "shown once - store it in the agent config"}


@router.post("/hosts/{hid}/rotate-token")
def rotate(hid: int, db: Session = Depends(get_db), admin: User = Depends(require("host:write"))):
    h = db.get(Host, hid)
    if not h:
        raise HTTPException(404)
    token = new_host_token()
    h.token_hash = hash_token(token)
    audit.record(db, "host_token_rotated", actor=admin.username, host=h.name, severity="warning")
    db.commit()
    return {"agent_token": token}
