from __future__ import annotations
import hashlib
import time

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from miftah_common.crypto import canonical
from .models import AuditEvent

GENESIS = "0" * 64


def _digest(prev: str, ev: dict) -> str:
    return hashlib.sha256(prev.encode() + canonical(ev)).hexdigest()


def _body(e: AuditEvent) -> dict:
    return {"ts_us": e.ts_us, "event_type": e.event_type, "severity": e.severity,
            "actor": e.actor, "host": e.host, "target": e.target, "details": e.details}


def record(db: Session, event_type: str, *, actor: str = "system", severity: str = "info",
           host: str = "", target: str = "", details: dict | None = None) -> AuditEvent:
    # Serialise writers so the chain stays linear even with concurrent requests.
    db.execute(text("SELECT pg_advisory_xact_lock(727001)"))
    last = db.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(1)).first()
    prev = last.hash if last else GENESIS
    ev = AuditEvent(ts_us=time.time_ns() // 1000, event_type=event_type, severity=severity,
                    actor=actor, host=host, target=target, details=details or {}, prev_hash=prev, hash="")
    ev.hash = _digest(prev, _body(ev))
    db.add(ev)
    db.flush()
    return ev


def verify_chain(db: Session) -> dict:
    prev, count = GENESIS, 0
    for e in db.scalars(select(AuditEvent).order_by(AuditEvent.id)):
        if e.prev_hash != prev or e.hash != _digest(prev, _body(e)):
            return {"ok": False, "count": count, "broken_at": e.id, "head": prev}
        prev, count = e.hash, count + 1
    return {"ok": True, "count": count, "broken_at": None, "head": prev}
