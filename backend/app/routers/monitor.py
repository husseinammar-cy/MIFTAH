from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..db import get_db
from ..models import AccessRequest, AuditEvent, DriftAlert, Grant, Host, User
from ..routers.hosts import host_view
from ..routers.requests import grant_view
from ..models import now
from ..security import current_user, require

router = APIRouter(prefix="/api", tags=["monitor"])


def audit_view(e: AuditEvent) -> dict:
    return {"id": e.id, "ts": e.ts_us / 1_000_000, "type": e.event_type, "severity": e.severity, "actor": e.actor,
            "host": e.host, "target": e.target, "details": e.details, "hash": e.hash, "prev_hash": e.prev_hash}


def drift_view(a: DriftAlert) -> dict:
    return {"id": a.id, "host": a.host.name, "kind": a.kind, "file": a.file, "detail": a.detail, "severity": a.severity,
            "remediated": a.remediated, "status": a.status, "count": a.count, "first_seen": a.first_seen, "last_seen": a.last_seen}


@router.get("/audit")
def audit_list(limit: int = 100, severity: str | None = None, event_type: str | None = None,
               db: Session = Depends(get_db), _: User = Depends(require("audit:read"))):
    q = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(min(limit, 500))
    if severity:
        q = q.where(AuditEvent.severity == severity)
    if event_type:
        q = q.where(AuditEvent.event_type == event_type)
    return [audit_view(e) for e in db.scalars(q)]


@router.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db), _: User = Depends(require("audit:read"))):
    return audit.verify_chain(db)


@router.get("/drift")
def drift_list(db: Session = Depends(get_db), _: User = Depends(require("drift:read"))):
    return [drift_view(a) for a in db.scalars(select(DriftAlert).order_by(DriftAlert.status, DriftAlert.last_seen.desc()).limit(200))]


@router.post("/drift/{aid}/resolve")
def drift_resolve(aid: int, db: Session = Depends(get_db), admin: User = Depends(require("drift:resolve"))):
    a = db.get(DriftAlert, aid)
    if not a:
        raise HTTPException(404)
    a.status = "resolved"
    audit.record(db, "drift_resolved", actor=admin.username, host=a.host.name, target=a.file or a.kind)
    db.commit()
    return drift_view(a)


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(require("overview:read"))):
    live_q = select(Grant).where(Grant.status.in_(("pending_apply", "active", "revoke_pending"))).order_by(Grant.expires_at)
    if user.role == "employee":
        live_q = live_q.where(Grant.user_id == user.id)
    hosts = [host_view(h) for h in db.scalars(select(Host).order_by(Host.id))]
    live = [grant_view(g) for g in db.scalars(live_q)]
    open_drift = db.scalar(select(func.count()).select_from(DriftAlert).where(DriftAlert.status == "open"))
    pending = db.scalar(select(func.count()).select_from(AccessRequest).where(AccessRequest.status == "pending"))
    recent = [] if user.role == "employee" else [audit_view(e) for e in db.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(12))]
    return {"hosts": hosts, "live_grants": live, "open_drift": open_drift, "pending_requests": pending,
            "recent_events": recent, "chain": audit.verify_chain(db) if user.role != "employee" else None}


@router.get("/stats")
def stats(db: Session = Depends(get_db), _: User = Depends(require("audit:read"))):
    reqs = list(db.scalars(select(AccessRequest)))
    by_status = Counter(r.status for r in reqs)
    by_dept = Counter((r.requester.department.name if r.requester.department else "—") for r in reqs)
    by_tpl = Counter((r.template.key, r.template.title) for r in reqs)
    approved, rejected = by_status.get("approved", 0), by_status.get("rejected", 0)
    waits = [(r.decided_at - r.created_at).total_seconds() for r in reqs if r.status == "approved" and r.decided_at]
    today = now().date()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    per_day = Counter(g.issued_at.date() for g in db.scalars(select(Grant)))
    return {
        "requests_by_status": dict(by_status),
        "requests_by_department": dict(by_dept),
        "top_templates": [{"key": k, "title": t, "count": c} for (k, t), c in by_tpl.most_common(5)],
        "approval_rate": approved / (approved + rejected) if approved + rejected else None,
        "avg_approval_seconds": sum(waits) / len(waits) if waits else None,
        "grants_per_day": [{"date": d.isoformat(), "count": per_day.get(d, 0)} for d in days],
        "open_drift": db.scalar(select(func.count()).select_from(DriftAlert).where(DriftAlert.status == "open")),
    }
