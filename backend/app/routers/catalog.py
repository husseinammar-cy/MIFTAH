from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from miftah_common.sudoers import ValidationError, validate_argv, validate_run_as
from .. import audit
from ..db import get_db
from ..models import Department, Host, Policy, PrivilegeTemplate, User
from ..schemas import DepartmentIn, DepartmentOut, PolicyIn, PolicyOut, TemplateIn, TemplateOut
from ..security import ROLES, current_user, require
from ..signing import public_key_pem
from miftah_common import crypto

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/departments", response_model=list[DepartmentOut])
def departments(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return db.scalars(select(Department).order_by(Department.id)).all()


@router.post("/departments", response_model=DepartmentOut, status_code=201)
def create_department(body: DepartmentIn, db: Session = Depends(get_db), admin: User = Depends(require("catalog:write"))):
    name = body.name.strip()
    if db.scalars(select(Department).where(Department.name == name)).first():
        raise HTTPException(409, "department exists")
    d = Department(name=name, description=body.description)
    db.add(d)
    audit.record(db, "department_created", actor=admin.username, target=name)
    db.commit()
    return d


@router.get("/templates", response_model=list[TemplateOut])
def templates(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _visible_templates(db, user)


def _visible_templates(db: Session, user: User) -> list[PrivilegeTemplate]:
    """Employees only ever see the privileges they could actually request (their department + an active policy for their role).
    Restricted commands are not even listed to them: the catalogue itself is need-to-know."""
    tpls = list(db.scalars(select(PrivilegeTemplate).order_by(PrivilegeTemplate.id)))
    if user.role != "employee":
        return tpls
    with_policy = {p.template_id for p in db.scalars(select(Policy).where(Policy.requester_role == user.role, Policy.active.is_(True)))}
    return [t for t in tpls if t.id in with_policy and (not t.departments or user.department_id in {d.id for d in t.departments})]


@router.post("/templates", response_model=TemplateOut, status_code=201)
def create_template(body: TemplateIn, db: Session = Depends(get_db), admin: User = Depends(require("catalog:write"))):
    try:
        cmds = [validate_argv(c) for c in body.commands]
        run_as = validate_run_as(body.run_as)
        if not cmds or len(cmds) > 8:
            raise ValidationError("1-8 commands required")
    except ValidationError as e:
        audit.record(db, "template_rejected", actor=admin.username, severity="warning", target=body.key, details={"error": str(e)})
        db.commit()
        raise HTTPException(422, str(e))
    if db.scalars(select(PrivilegeTemplate).where(PrivilegeTemplate.key == body.key)).first():
        raise HTTPException(409, "template key exists")
    deps = list(db.scalars(select(Department).where(Department.id.in_(body.department_ids)))) if body.department_ids else []
    if len(deps) != len(set(body.department_ids)):
        raise HTTPException(422, "unknown department id")
    t = PrivilegeTemplate(**body.model_dump(exclude={"commands", "run_as", "department_ids"}), commands=cmds, run_as=run_as,
                          departments=deps)
    db.add(t)
    audit.record(db, "template_created", actor=admin.username, target=t.key, details={"commands": cmds, "departments": [d.name for d in deps]})
    db.commit()
    return t


@router.post("/templates/{tid}/deactivate", response_model=TemplateOut)
def deactivate_template(tid: int, db: Session = Depends(get_db), admin: User = Depends(require("catalog:write"))):
    t = db.get(PrivilegeTemplate, tid)
    if not t:
        raise HTTPException(404)
    t.active = False
    audit.record(db, "template_deactivated", actor=admin.username, target=t.key, severity="warning")
    db.commit()
    return t


@router.get("/policies", response_model=list[PolicyOut])
def policies(db: Session = Depends(get_db), user: User = Depends(current_user)):
    ps = db.scalars(select(Policy).order_by(Policy.id)).all()
    if user.role == "employee":
        ok = {t.id for t in _visible_templates(db, user)}
        ps = [p for p in ps if p.requester_role == user.role and p.template_id in ok]
    return ps


@router.post("/policies", response_model=PolicyOut, status_code=201)
def create_policy(body: PolicyIn, db: Session = Depends(get_db), admin: User = Depends(require("catalog:write"))):
    sel = body.host_tag.strip()
    if sel in ("", "*", "all", "ALL", "any"):
        raise HTTPException(422, "blanket host selectors are forbidden: name a host or a specific tag")
    if body.requester_role not in ROLES or body.approver_role not in ("approver", "admin"):
        raise HTTPException(422, "invalid role")
    if not db.get(PrivilegeTemplate, body.template_id):
        raise HTTPException(404, "template not found")
    p = Policy(**body.model_dump() | {"host_tag": sel})
    db.add(p)
    audit.record(db, "policy_created", actor=admin.username, target=p.name, severity="warning", details=body.model_dump())
    db.commit()
    return p


@router.post("/policies/{pid}/deactivate", response_model=PolicyOut)
def deactivate_policy(pid: int, db: Session = Depends(get_db), admin: User = Depends(require("catalog:write"))):
    p = db.get(Policy, pid)
    if not p:
        raise HTTPException(404)
    p.active = False
    audit.record(db, "policy_deactivated", actor=admin.username, target=p.name, severity="warning")
    db.commit()
    return p


@router.get("/server-key")
def server_key(_: User = Depends(current_user)):
    pem = public_key_pem()
    return {"public_key_pem": pem.decode(), "fingerprint": crypto.fingerprint(crypto.load_public_key(pem))}
