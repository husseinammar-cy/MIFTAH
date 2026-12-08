from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, config
from ..db import get_db
from ..models import Department, User, now
from ..schemas import LoginIn, UserIn, UserOut, UserPatch
from ..security import PERMISSIONS, ROLES, check_password, current_user, hash_password, make_token, require
from miftah_common.sudoers import ValidationError, validate_user

router = APIRouter(prefix="/api", tags=["auth"])
_DUMMY = hash_password("dummy-password-for-timing")


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalars(select(User).where(User.username == body.username)).first()
    if user and user.locked_until and user.locked_until > now():
        audit.record(db, "login_blocked_locked", actor=body.username, severity="warning")
        db.commit()
        raise HTTPException(423, "account temporarily locked")
    ok = check_password(body.password, user.password_hash if user else _DUMMY)  # constant-ish time
    if not user or not user.active or not ok:
        if user:
            user.failed_logins += 1
            if user.failed_logins >= config.LOGIN_MAX_FAILURES:
                user.locked_until = now() + timedelta(seconds=config.LOGIN_LOCK_SECONDS)
                user.failed_logins = 0
                audit.record(db, "account_locked", actor=user.username, severity="critical")
        audit.record(db, "login_failed", actor=body.username, severity="warning")
        db.commit()
        raise HTTPException(401, "invalid credentials")
    user.failed_logins, user.locked_until = 0, None
    audit.record(db, "login_ok", actor=user.username)
    db.commit()
    return {"token": make_token(user), "user": UserOut.model_validate(user)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    perms = sorted(p for p, roles in PERMISSIONS.items() if user.role in roles)
    return {"user": UserOut.model_validate(user), "permissions": perms}


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require("user:write"))):
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db), admin: User = Depends(require("user:write"))):
    if body.role not in ROLES:
        raise HTTPException(422, "unknown role")
    if body.linux_username:
        try:
            validate_user(body.linux_username)
        except ValidationError as e:
            raise HTTPException(422, str(e))
    if db.scalars(select(User).where(User.username == body.username)).first():
        raise HTTPException(409, "username exists")
    if body.department_id is not None and not db.get(Department, body.department_id):
        raise HTTPException(422, "unknown department")
    u = User(department_id=body.department_id, username=body.username, full_name=body.full_name, role=body.role,
             linux_username=body.linux_username, password_hash=hash_password(body.password))
    db.add(u)
    audit.record(db, "user_created", actor=admin.username, target=u.username, details={"role": u.role})
    db.commit()
    return u


@router.patch("/users/{uid}", response_model=UserOut)
def patch_user(uid: int, body: UserPatch, db: Session = Depends(get_db), admin: User = Depends(require("user:write"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404)
    changes = {}
    if body.role is not None:
        if body.role not in ROLES:
            raise HTTPException(422, "unknown role")
        if u.id == admin.id and body.role != "admin":
            raise HTTPException(409, "you cannot demote yourself")
        changes["role"] = [u.role, body.role]; u.role = body.role
    if body.linux_username is not None:
        try:
            validate_user(body.linux_username)
        except ValidationError as e:
            raise HTTPException(422, str(e))
        changes["linux_username"] = [u.linux_username, body.linux_username]; u.linux_username = body.linux_username
    if body.department_id is not None:
        if not db.get(Department, body.department_id):
            raise HTTPException(422, "unknown department")
        changes["department_id"] = [u.department_id, body.department_id]; u.department_id = body.department_id
    if body.active is not None:
        if u.id == admin.id and not body.active:
            raise HTTPException(409, "you cannot disable yourself")
        changes["active"] = [u.active, body.active]; u.active = body.active
    audit.record(db, "user_updated", actor=admin.username, target=u.username, severity="warning", details=changes)
    db.commit()
    return u
