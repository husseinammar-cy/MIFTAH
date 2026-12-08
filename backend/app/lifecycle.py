"""Grant/request lifecycle helpers shared by routers and the background sweeper."""
from __future__ import annotations
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit, signing
from .models import AccessRequest, Grant, now


def start_revocation(db: Session, g: Grant, reason: str, actor: str) -> None:
    if g.status not in ("pending_apply", "active"):
        return
    signing.sign_revocation(g, reason)
    audit.record(db, "grant_revoke_issued", actor=actor, host=g.host.name, target=g.id,
                 severity="warning" if reason != "expired" else "info",
                 details={"reason": reason, "user": g.linux_username})


def sweep(db: Session) -> dict:
    """Expire overdue grants (signed revoke) and stale pending requests."""
    t = now()
    expired = 0
    for g in db.scalars(select(Grant).where(Grant.status.in_(("pending_apply", "active")), Grant.expires_at <= t)):
        start_revocation(db, g, "expired", "system")
        expired += 1
    stale = 0
    for r in db.scalars(select(AccessRequest).where(AccessRequest.status == "pending", AccessRequest.expires_at <= t)):
        r.status = "expired"
        audit.record(db, "request_expired", target=str(r.id), host=r.host.name)
        stale += 1
    if expired or stale:
        db.commit()
    return {"grants_expired": expired, "requests_expired": stale}
