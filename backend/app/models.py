from __future__ import annotations
from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, String, Table, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")


# A template with NO rows here is allowed for every department (keeps old data working).
template_departments = Table(
    "template_departments", Base.metadata,
    Column("template_id", ForeignKey("templates.id"), primary_key=True),
    Column("department_id", ForeignKey("departments.id"), primary_key=True))


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(128), default="")
    password_hash: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16))  # employee|approver|admin|auditor
    linux_username: Mapped[str | None] = mapped_column(String(32), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    department: Mapped["Department | None"] = relationship()


class Host(Base):
    __tablename__ = "hosts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(63), unique=True)
    tags: Mapped[str] = mapped_column(String(256), default="")  # comma separated
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    agent_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reported_grants: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PrivilegeTemplate(Base):
    """A catalogue entry: the ONLY things that can ever be granted."""
    __tablename__ = "templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(48), unique=True)
    title: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    run_as: Mapped[str] = mapped_column(String(32), default="root")
    commands: Mapped[list] = mapped_column(JSON)  # list of argv lists
    risk: Mapped[str] = mapped_column(String(8), default="low")
    max_minutes: Mapped[int] = mapped_column(Integer, default=60)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    departments: Mapped[list[Department]] = relationship(secondary=template_departments, order_by="Department.id")


class Policy(Base):
    """Deny by default: a request is only possible if a policy explicitly allows it."""
    __tablename__ = "policies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(96))
    template_id: Mapped[int] = mapped_column(ForeignKey("templates.id"))
    requester_role: Mapped[str] = mapped_column(String(16))
    host_tag: Mapped[str] = mapped_column(String(63))  # a tag or an exact host name; never '*'
    max_minutes: Mapped[int] = mapped_column(Integer, default=30)
    approver_role: Mapped[str] = mapped_column(String(16), default="approver")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    template: Mapped[PrivilegeTemplate] = relationship()


class AccessRequest(Base):
    __tablename__ = "requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id"))
    template_id: Mapped[int] = mapped_column(ForeignKey("templates.id"))
    policy_id: Mapped[int] = mapped_column(ForeignKey("policies.id"))
    justification: Mapped[str] = mapped_column(Text)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending|approved|rejected|cancelled|expired
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    requester: Mapped[User] = relationship(foreign_keys=[requester_id])
    decided_by: Mapped[User | None] = relationship(foreign_keys=[decided_by_id])
    host: Mapped[Host] = relationship()
    template: Mapped[PrivilegeTemplate] = relationship()


class Grant(Base):
    __tablename__ = "grants"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # uuid4 hex
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id"))
    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    template_id: Mapped[int] = mapped_column(ForeignKey("templates.id"))
    linux_username: Mapped[str] = mapped_column(String(32))
    # pending_apply -> active -> revoke_pending -> revoked|expired ; or failed
    status: Mapped[str] = mapped_column(String(16), default="pending_apply")
    payload: Mapped[dict] = mapped_column(JSON)
    signature: Mapped[str] = mapped_column(Text)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoke_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revoke_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    revoke_signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    host: Mapped[Host] = relationship()
    user: Mapped[User] = relationship()
    template: Mapped[PrivilegeTemplate] = relationship()
    request: Mapped[AccessRequest] = relationship()


class DriftAlert(Base):
    __tablename__ = "drift_alerts"
    __table_args__ = (UniqueConstraint("host_id", "fingerprint"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(48))
    file: Mapped[str] = mapped_column(String(256), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(10), default="warning")
    remediated: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open|resolved
    count: Mapped[int] = mapped_column(Integer, default=1)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    host: Mapped[Host] = relationship()


class AuditEvent(Base):
    """Append-only, hash-chained: hash = SHA256(prev_hash || canonical(event))."""
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts_us: Mapped[int] = mapped_column(BigInteger)
    event_type: Mapped[str] = mapped_column(String(48))
    severity: Mapped[str] = mapped_column(String(10), default="info")
    actor: Mapped[str] = mapped_column(String(64), default="system")
    host: Mapped[str] = mapped_column(String(63), default="")
    target: Mapped[str] = mapped_column(String(96), default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
