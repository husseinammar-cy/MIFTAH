"""Deny-by-default policy evaluation."""
from __future__ import annotations
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Host, Policy, PrivilegeTemplate, User


@dataclass
class Decision:
    allowed: bool
    reason: str
    policy: Policy | None = None
    max_minutes: int = 0


def host_matches(host: Host, selector: str) -> bool:
    tags = {t.strip() for t in host.tags.split(",") if t.strip()}
    return selector == host.name or selector in tags


def evaluate(db: Session, user: User, host: Host, tpl: PrivilegeTemplate, minutes: int) -> Decision:
    if not tpl.active:
        return Decision(False, "privilege template is disabled")
    if not host.active:
        return Decision(False, "host is disabled")
    if not user.linux_username:
        return Decision(False, "user has no linux account mapped")
    if tpl.departments and (user.department_id is None or user.department_id not in {d.id for d in tpl.departments}):
        return Decision(False, "your department is not allowed to request this command")
    policies = db.scalars(select(Policy).where(
        Policy.template_id == tpl.id, Policy.requester_role == user.role, Policy.active.is_(True))).all()
    candidates = [p for p in policies if host_matches(host, p.host_tag)]
    if not candidates:
        return Decision(False, "no policy allows this role to request this privilege on this host (deny by default)")
    best = max(candidates, key=lambda p: min(p.max_minutes, tpl.max_minutes))
    cap = min(best.max_minutes, tpl.max_minutes)
    if minutes > cap:
        return Decision(False, f"requested duration exceeds the allowed maximum of {cap} minutes", best, cap)
    return Decision(True, "allowed by policy", best, cap)
