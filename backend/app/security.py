from __future__ import annotations
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import Host, User

ROLES = ("employee", "approver", "admin", "auditor")

# RBAC matrix. Anything not listed here is denied.
PERMISSIONS: dict[str, set[str]] = {
    "request:create": {"employee", "approver", "admin"},
    "request:approve": {"approver", "admin"},
    "grant:revoke": {"approver", "admin"},
    "catalog:write": {"admin"},
    "host:write": {"admin"},
    "user:write": {"admin"},
    "audit:read": {"auditor", "admin", "approver"},
    "drift:read": {"auditor", "admin", "approver"},
    "drift:resolve": {"admin"},
    "overview:read": set(ROLES),
}

bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=int(os.getenv("MIFTAH_BCRYPT_ROUNDS", "12")))).decode()


def check_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(seconds=config.JWT_TTL_SECONDS)
    return jwt.encode({"sub": str(user.id), "role": user.role, "exp": exp}, config.jwt_secret(), algorithm="HS256")


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)) -> User:
    if not cred:
        raise HTTPException(401, "authentication required")
    try:
        data = jwt.decode(cred.credentials, config.jwt_secret(), algorithms=["HS256"])
        user = db.get(User, int(data["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "invalid or expired token")
    # The role in the token is NOT trusted: always re-read it from the database.
    if not user or not user.active:
        raise HTTPException(401, "account disabled")
    return user


def require(perm: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in PERMISSIONS.get(perm, set()):
            raise HTTPException(403, f"role '{user.role}' lacks permission '{perm}'")
        return user
    return dep


def hash_token(tok: str) -> str:
    return hashlib.sha256(tok.encode()).hexdigest()


def new_host_token() -> str:
    return "mfh_" + secrets.token_urlsafe(32)


def current_host(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)) -> Host:
    if not cred:
        raise HTTPException(401, "agent token required")
    host = db.query(Host).filter(Host.token_hash == hash_token(cred.credentials), Host.active.is_(True)).first()
    if not host:
        raise HTTPException(401, "unknown agent token")
    return host
