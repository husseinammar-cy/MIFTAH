"""Issuing signed grants and signed revocations."""
from __future__ import annotations
import secrets
import uuid
from datetime import datetime, timedelta

from miftah_common import crypto
from miftah_common.sudoers import (validate_argv, validate_hostname, validate_run_as, validate_user)

from . import config
from .models import AccessRequest, Grant, now


def public_key_pem() -> bytes:
    return crypto.public_pem(config.signing_key())


def issue_grant(req: AccessRequest, approver_username: str, minutes: int) -> Grant:
    tpl, host, user = req.template, req.host, req.requester
    # Validate AGAIN at signing time - never sign anything we would not accept.
    cmds = [validate_argv(c) for c in tpl.commands]
    payload = {
        "type": "grant",
        "grant_id": uuid.uuid4().hex,
        "host": validate_hostname(host.name),
        "user": validate_user(user.linux_username or ""),
        "run_as": validate_run_as(tpl.run_as),
        "commands": cmds,
        "template": tpl.key,
        "requester": user.username,
        "approver": approver_username,
        "not_before": int(now().timestamp()),
        "expires_at": int((now() + timedelta(minutes=minutes)).timestamp()),
        "nonce": secrets.token_hex(16),
    }
    sig = crypto.sign_payload(config.signing_key(), payload)
    return Grant(id=payload["grant_id"], request_id=req.id, host_id=host.id, user_id=user.id,
                 template_id=tpl.id, linux_username=payload["user"], status="pending_apply",
                 payload=payload, signature=sig, expires_at=datetime.fromtimestamp(payload["expires_at"], tz=now().tzinfo))


def sign_revocation(grant: Grant, reason: str) -> None:
    payload = {"type": "revoke", "grant_id": grant.id, "host": grant.host.name,
               "reason": reason, "issued_at": int(now().timestamp())}
    grant.revoke_payload = payload
    grant.revoke_signature = crypto.sign_payload(config.signing_key(), payload)
    grant.revoke_reason = reason
    grant.status = "revoke_pending"
