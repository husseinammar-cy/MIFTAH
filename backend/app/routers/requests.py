from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, config, lifecycle, policy, signing
from ..db import get_db
from ..models import AccessRequest, AuditEvent, Grant, Host, PrivilegeTemplate, User, now
from ..schemas import DecisionIn, RequestIn, RevokeIn
from ..security import current_user, require

router = APIRouter(prefix="/api", tags=["requests"])
MAX_PENDING_PER_USER = 10


def req_view(r: AccessRequest) -> dict:
    return {"id": r.id, "requester": r.requester.username,
            "department": r.requester.department.name if r.requester.department else None, "host": r.host.name, "host_id": r.host_id,
            "template": r.template.key, "template_title": r.template.title, "risk": r.template.risk,
            "commands": r.template.commands, "justification": r.justification,
            "duration_minutes": r.duration_minutes, "status": r.status, "created_at": r.created_at,
            "expires_at": r.expires_at, "decided_by": r.decided_by.username if r.decided_by else None,
            "decided_at": r.decided_at, "decision_note": r.decision_note}


def grant_view(g: Grant) -> dict:
    remaining = max(0, int((g.expires_at - now()).total_seconds())) if g.status in ("pending_apply", "active", "revoke_pending") else 0
    return {"id": g.id, "request_id": g.request_id, "host": g.host.name, "user": g.user.username,
            "linux_username": g.linux_username, "template": g.template.key, "template_title": g.template.title,
            "risk": g.template.risk, "commands": g.payload["commands"], "approver": g.payload["approver"],
            "status": g.status, "issued_at": g.issued_at, "expires_at": g.expires_at, "applied_at": g.applied_at,
            "ended_at": g.ended_at, "revoke_reason": g.revoke_reason, "remaining_seconds": remaining}


@router.post("/requests", status_code=201)
def create_request(body: RequestIn, db: Session = Depends(get_db), user: User = Depends(require("request:create"))):
    host, tpl = db.get(Host, body.host_id), db.get(PrivilegeTemplate, body.template_id)
    if not host or not tpl:
        raise HTTPException(404, "host or privilege not found")
    d = policy.evaluate(db, user, host, tpl, body.duration_minutes)
    if not d.allowed:
        audit.record(db, "request_denied_by_policy", actor=user.username, host=host.name, target=tpl.key,
                     severity="warning", details={"reason": d.reason, "minutes": body.duration_minutes})
        db.commit()
        raise HTTPException(403, d.reason)
    pending = db.scalars(select(AccessRequest).where(AccessRequest.requester_id == user.id, AccessRequest.status == "pending")).all()
    if len(pending) >= MAX_PENDING_PER_USER:
        raise HTTPException(429, "too many pending requests")
    live = db.scalars(select(Grant).where(Grant.user_id == user.id, Grant.host_id == host.id, Grant.template_id == tpl.id,
                                          Grant.status.in_(("pending_apply", "active", "revoke_pending")))).first()
    if live or any(p.host_id == host.id and p.template_id == tpl.id for p in pending):
        raise HTTPException(409, "you already have a pending request or live grant for this privilege on this host")
    r = AccessRequest(requester_id=user.id, host_id=host.id, template_id=tpl.id, policy_id=d.policy.id,
                      justification=body.justification, duration_minutes=body.duration_minutes,
                      expires_at=now() + timedelta(seconds=config.REQUEST_TTL_SECONDS))
    db.add(r)
    db.flush()
    audit.record(db, "request_created", actor=user.username, host=host.name, target=f"req:{r.id}",
                 details={"privilege": tpl.key, "minutes": r.duration_minutes, "risk": tpl.risk})
    db.commit()
    db.refresh(r)
    return req_view(r)


@router.get("/requests")
def list_requests(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(AccessRequest).order_by(AccessRequest.id.desc()).limit(200)
    if user.role == "employee":
        q = q.where(AccessRequest.requester_id == user.id)
    if status:
        q = q.where(AccessRequest.status == status)
    return [req_view(r) for r in db.scalars(q)]


def _pending_or_404(db: Session, rid: int) -> AccessRequest:
    r = db.scalars(select(AccessRequest).where(AccessRequest.id == rid).with_for_update()).first()
    if not r:
        raise HTTPException(404)
    if r.status != "pending":
        raise HTTPException(409, f"request is already {r.status}")
    return r


@router.post("/requests/{rid}/approve")
def approve(rid: int, body: DecisionIn, db: Session = Depends(get_db), approver: User = Depends(require("request:approve"))):
    r = _pending_or_404(db, rid)
    if r.requester_id == approver.id:
        audit.record(db, "self_approval_blocked", actor=approver.username, host=r.host.name, target=f"req:{r.id}", severity="critical")
        db.commit()
        raise HTTPException(403, "self-approval is forbidden")
    if r.expires_at <= now():
        r.status = "expired"
        db.commit()
        raise HTTPException(409, "request expired before a decision was made")
    minutes = body.duration_minutes or r.duration_minutes
    if minutes > r.duration_minutes:
        raise HTTPException(422, "an approver may shorten a request but never extend it")
    # Re-evaluate: policy/catalogue may have changed since the request was made.
    d = policy.evaluate(db, r.requester, r.host, r.template, minutes)
    if not d.allowed:
        audit.record(db, "approval_blocked_by_policy", actor=approver.username, host=r.host.name, target=f"req:{r.id}",
                     severity="warning", details={"reason": d.reason})
        db.commit()
        raise HTTPException(403, d.reason)
    if d.policy.approver_role == "admin" and approver.role != "admin":
        raise HTTPException(403, "this policy requires an admin approver")
    g = signing.issue_grant(r, approver.username, minutes)
    r.status, r.decided_by_id, r.decided_at, r.decision_note = "approved", approver.id, now(), body.note
    db.add(g)
    audit.record(db, "request_approved", actor=approver.username, host=r.host.name, target=f"req:{r.id}",
                 details={"requester": r.requester.username, "minutes": minutes, "grant": g.id, "note": body.note})
    audit.record(db, "grant_signed", actor="system", host=r.host.name, target=g.id,
                 details={"user": g.linux_username, "expires_at": g.payload["expires_at"], "signature": g.signature[:24] + "…"})
    db.commit()
    return req_view(r)


@router.post("/requests/{rid}/reject")
def reject(rid: int, body: DecisionIn, db: Session = Depends(get_db), approver: User = Depends(require("request:approve"))):
    r = _pending_or_404(db, rid)
    if r.requester_id == approver.id:
        raise HTTPException(403, "you cannot decide your own request")
    r.status, r.decided_by_id, r.decided_at, r.decision_note = "rejected", approver.id, now(), body.note
    audit.record(db, "request_rejected", actor=approver.username, host=r.host.name, target=f"req:{r.id}", details={"note": body.note})
    db.commit()
    return req_view(r)


@router.post("/requests/{rid}/cancel")
def cancel(rid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    r = _pending_or_404(db, rid)
    if r.requester_id != user.id:
        raise HTTPException(403, "only the requester can cancel")
    r.status = "cancelled"
    audit.record(db, "request_cancelled", actor=user.username, host=r.host.name, target=f"req:{r.id}")
    db.commit()
    return req_view(r)


@router.get("/grants")
def list_grants(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(Grant).order_by(Grant.issued_at.desc()).limit(200)
    if user.role == "employee":
        q = q.where(Grant.user_id == user.id)
    if status == "live":
        q = q.where(Grant.status.in_(("pending_apply", "active", "revoke_pending")))
    elif status:
        q = q.where(Grant.status == status)
    return [grant_view(g) for g in db.scalars(q)]


@router.post("/grants/{gid}/revoke")
def revoke(gid: str, body: RevokeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    g = db.scalars(select(Grant).where(Grant.id == gid).with_for_update()).first()
    if not g:
        raise HTTPException(404)
    own = g.user_id == user.id
    if not own and user.role not in ("approver", "admin"):
        raise HTTPException(403, "not allowed to revoke this grant")
    if g.status not in ("pending_apply", "active"):
        raise HTTPException(409, f"grant is {g.status}")
    lifecycle.start_revocation(db, g, body.reason or "manual revoke", user.username)
    db.commit()
    return grant_view(g)


@router.get("/grants/{gid}/timeline")
def grant_timeline(gid: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    g = db.get(Grant, gid)
    if not g or (user.role == "employee" and g.user_id != user.id):
        raise HTTPException(404)
    events = db.scalars(select(AuditEvent).where(AuditEvent.target.in_((g.id, f"req:{g.request_id}"))).order_by(AuditEvent.id))
    return [{"ts": e.ts_us / 1_000_000, "type": e.event_type, "actor": e.actor, "host": e.host, "details": e.details}
            for e in events]
