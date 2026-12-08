from __future__ import annotations
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    username: str
    password: str


class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    description: str = ""


class DepartmentOut(ORM):
    id: int
    name: str
    description: str


class UserIn(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,64}$")
    full_name: str = ""
    password: str = Field(min_length=10)
    role: str
    linux_username: str | None = None
    department_id: int | None = None


class UserPatch(BaseModel):
    role: str | None = None
    department_id: int | None = None
    linux_username: str | None = None
    active: bool | None = None


class UserOut(ORM):
    id: int
    username: str
    full_name: str
    role: str
    linux_username: str | None
    active: bool
    department: DepartmentOut | None = None


class HostIn(BaseModel):
    name: str
    tags: str = ""


class TemplateIn(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,47}$")
    title: str
    description: str = ""
    run_as: str = "root"
    commands: list[list[str]]
    risk: str = Field(default="low", pattern="^(low|medium|high)$")
    max_minutes: int = Field(default=60, ge=1, le=480)
    department_ids: list[int] = []


class TemplateOut(ORM):
    id: int
    key: str
    title: str
    description: str
    run_as: str
    commands: list
    risk: str
    max_minutes: int
    active: bool
    departments: list[DepartmentOut] = []


class PolicyIn(BaseModel):
    name: str
    template_id: int
    requester_role: str
    host_tag: str
    max_minutes: int = Field(default=30, ge=1, le=480)
    approver_role: str = "approver"


class PolicyOut(ORM):
    id: int
    name: str
    template_id: int
    requester_role: str
    host_tag: str
    max_minutes: int
    approver_role: str
    active: bool


class RequestIn(BaseModel):
    host_id: int
    template_id: int
    duration_minutes: int = Field(ge=1, le=480)
    justification: str = Field(min_length=10, max_length=1000)


class DecisionIn(BaseModel):
    note: str = Field(default="", max_length=500)
    duration_minutes: int | None = Field(default=None, ge=1, le=480)


class RevokeIn(BaseModel):
    reason: str = Field(default="manual revoke", max_length=200)


class AgentAck(BaseModel):
    grant_id: str
    event: str  # applied | removed | rejected
    detail: str = ""


class AgentDrift(BaseModel):
    kind: str
    file: str = ""
    detail: str = ""
    severity: str = "warning"
    remediated: bool = False


class AgentSync(BaseModel):
    hostname: str
    agent_version: str = ""
    applied_grants: list[str] = []
    drift: list[AgentDrift] = []
    acks: list[AgentAck] = []
