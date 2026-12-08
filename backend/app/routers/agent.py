import hashlib
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, signing
from ..db import get_db
from ..models import DriftAlert, Grant, Host, now
from ..schemas import AgentSync
from ..security import current_host

router = APIRouter(prefix="/agent", tags=["agent"])
GRACE = timedelta(seconds=20)  # time allowed between 'applied' ack and the agent reporting it


@router.get("/server-key")
def key():
    return {"public_key_pem": signing.public_key_pem().decode()}


def _drift(db: Session, host: Host, kind: str, file: str, detail: str, severity: str, remediated: bool) -> None:
    fp = hashlib.sha256(f"{kind}|{file}|{detail}".encode()).hexdigest()
    a = db.scalars(select(DriftAlert).where(DriftAlert.host_id == host.id, DriftAlert.fingerprint == fp)).first()
    if a:
        previous_seen = a.last_seen  # compare BEFORE overwriting, otherwise a resolved alert never re-opens
        a.last_seen, a.count, a.remediated = now(), a.count + 1, remediated or a.remediated
        if a.status == "resolved" and (a.last_seen - previous_seen).total_seconds() > 60:
            a.status = "open"
        return
    db.add(DriftAlert(host_id=host.id, fingerprint=fp, kind=kind, file=file, detail=detail,
                      severity=severity, remediated=remediated))
    audit.record(db, "drift_detected", actor="agent", host=host.name, target=file or kind,
                 severity="critical" if severity == "critical" else "warning",
                 details={"kind": kind, "detail": detail, "remediated": remediated})


@router.post("/sync")
def sync(body: AgentSync, db: Session = Depends(get_db), host: Host = Depends(current_host)):
    if body.hostname != host.name:
        audit.record(db, "agent_hostname_mismatch", actor="agent", host=host.name, severity="critical",
                     details={"claimed": body.hostname})
        db.commit()
        raise HTTPException(403, "token does not belong to this hostname")
    host.last_seen, host.agent_version, host.reported_grants = now(), body.agent_version, body.applied_grants

    for ack in body.acks:
        g = db.scalars(select(Grant).where(Grant.id == ack.grant_id, Grant.host_id == host.id).with_for_update()).first()
        if not g:
            audit.record(db, "ack_for_unknown_grant", actor="agent", host=host.name, severity="warning", target=ack.grant_id)
            continue
        if ack.event == "applied" and g.status == "pending_apply":
            g.status, g.applied_at = "active", now()
            audit.record(db, "grant_applied", actor="agent", host=host.name, target=g.id,
                         details={"user": g.linux_username, "expires_at": g.payload["expires_at"]})
        elif ack.event == "removed" and g.status in ("active", "revoke_pending", "pending_apply"):
            if g.revoke_reason == "expired" or (g.revoke_reason is None and now() >= g.expires_at):
                g.status, g.revoke_reason = "expired", g.revoke_reason or "expired"
            else:
                g.revoke_reason = g.revoke_reason or "removed-locally"
                g.status = "revoked"
            g.ended_at = now()
            audit.record(db, "grant_removed", actor="agent", host=host.name, target=g.id,
                         details={"final_status": g.status, "detail": ack.detail},
                         severity="info" if g.status in ("expired",) or g.revoke_reason != "removed-locally" else "warning")
        elif ack.event == "rejected" and g.status in ("pending_apply", "active"):
            g.status, g.ended_at, g.revoke_reason = "failed", now(), "agent-rejected"
            audit.record(db, "grant_rejected_by_agent", actor="agent", host=host.name, target=g.id,
                         severity="critical", details={"reason": ack.detail})

    for d in body.drift:
        _drift(db, host, d.kind[:48], d.file[:256], d.detail[:1000], d.severity if d.severity in ("warning", "critical") else "warning", d.remediated)

    # Cross-check what the agent says is installed against what the DB believes.
    reported = set(body.applied_grants)
    for g in db.scalars(select(Grant).where(Grant.host_id == host.id, Grant.status == "active")):
        if g.id not in reported and g.applied_at and now() - g.applied_at > GRACE:
            _drift(db, host, "grant_missing_on_host", g.id, "DB says active but the agent does not have it", "warning", False)
    revoke: list[dict] = []
    for g in db.scalars(select(Grant).where(Grant.host_id == host.id, Grant.id.in_(reported) if reported else False)):
        if g.status in ("revoked", "expired", "failed", "revoke_pending") and g.revoke_payload:
            revoke.append({"payload": g.revoke_payload, "signature": g.revoke_signature})
    known = {g.id for g in db.scalars(select(Grant).where(Grant.id.in_(reported)))} if reported else set()
    for gid in reported - known:
        _drift(db, host, "unknown_grant_on_host", gid, "agent holds a grant the server never issued", "critical", False)

    pending_revoke = db.scalars(select(Grant).where(Grant.host_id == host.id, Grant.status == "revoke_pending"))
    seen = {r["payload"]["grant_id"] for r in revoke}
    for g in pending_revoke:
        if g.id not in seen:
            revoke.append({"payload": g.revoke_payload, "signature": g.revoke_signature})
    apply = [{"payload": g.payload, "signature": g.signature} for g in db.scalars(
        select(Grant).where(Grant.host_id == host.id, Grant.status == "pending_apply", Grant.expires_at > now()))]
    db.commit()
    return {"server_time": int(now().timestamp()), "apply": apply, "revoke": revoke}
