"""MIFTAH agent core. Runs as root. Trusts ONLY: its Ed25519 public key and its
local policy file. Neither the server's API answers nor its database are trusted
on their own: every grant is re-verified here before any file is written."""
from __future__ import annotations

import json
import os
import pwd
import re
import secrets
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from miftah_common import crypto
from miftah_common.sudoers import (ValidationError, binary_is_trusted, render_sudoers, sha256_file,
                                   sha256_text, validate_argv, validate_grant_id, validate_user)

VERSION = "1.0.0"
CLOCK_SKEW = 30
PREFIX = "miftah-"


class Reject(Exception):
    """Grant refused. The message is reported to the server and logged."""


@dataclass
class Config:
    hostname: str
    server_public_key: str
    server_url: str = ""
    token: str = ""
    sudoers_dir: str = "/etc/sudoers.d"
    sudoers_main: str = "/etc/sudoers"
    state_dir: str = "/var/lib/miftah"
    visudo: str = "/usr/sbin/visudo"
    max_minutes: int = 120
    allowed_commands: list = field(default_factory=list)  # local allow-list (argv lists)
    allowed_users: list = field(default_factory=list)     # empty = any regular user
    min_uid: int = 1000
    remediate: bool = True
    require_trusted_binaries: bool = True
    poll_interval: float = 5.0
    ca_file: str = ""

    @staticmethod
    def load(path: str) -> "Config":
        raw = json.loads(Path(path).read_text())
        return Config(**raw)


class Agent:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.pub = crypto.load_public_key(Path(cfg.server_public_key).read_bytes())
        self.state_path = Path(cfg.state_dir) / "state.json"
        Path(cfg.state_dir).mkdir(parents=True, exist_ok=True, mode=0o700)
        self.state = self._load()
        self.log = lambda m: print(f"[miftah-agent] {m}", flush=True)
        if "baseline" not in self.state:
            self.snapshot_baseline()

    # ---------- state ----------
    def _load(self) -> dict:
        if self.state_path.exists():
            return json.loads(self.state_path.read_text())
        return {"grants": {}, "tombstones": {}, "acks": []}

    def _save(self) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(self.state, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.state_path)

    def _ack(self, grant_id: str, event: str, detail: str = "") -> None:
        self.state["acks"].append({"grant_id": grant_id, "event": event, "detail": detail[:300]})
        self._save()

    def _file(self, grant_id: str) -> str:
        return os.path.join(self.cfg.sudoers_dir, PREFIX + grant_id)

    # ---------- baseline of NON-MIFTAH sudo configuration ----------
    def _scan_unmanaged(self) -> dict:
        files = {}
        d = Path(self.cfg.sudoers_dir)
        if d.is_dir():
            for p in sorted(d.iterdir()):
                if p.is_file() and not p.name.startswith(PREFIX) and not p.name.startswith(".miftah-tmp"):
                    files[p.name] = sha256_file(str(p))
        main = sha256_file(self.cfg.sudoers_main) if os.path.exists(self.cfg.sudoers_main) else ""
        return {"files": files, "main": main}

    def snapshot_baseline(self) -> None:
        """Record the legitimate admin-managed sudo config. Re-run after intentional changes."""
        self.state["baseline"] = self._scan_unmanaged()
        self._save()

    # ---------- verification ----------
    def verify_grant(self, payload: dict, signature: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        c = self.cfg
        if not isinstance(payload, dict) or payload.get("type") != "grant":
            raise Reject("not a grant payload")
        if not crypto.verify_payload(self.pub, payload, signature):
            raise Reject("INVALID SIGNATURE")
        try:
            gid = validate_grant_id(payload["grant_id"])
            user = validate_user(payload["user"])
            if payload.get("run_as", "root") != "root":
                raise ValidationError("run_as other than root is not enabled on this agent")
            cmds = [validate_argv(x) for x in payload["commands"]]
            nbf, exp = int(payload["not_before"]), int(payload["expires_at"])
        except (KeyError, ValidationError, TypeError, ValueError) as e:
            raise Reject(f"malformed grant: {e}")
        if payload.get("host") != c.hostname:
            raise Reject(f"grant is for host {payload.get('host')!r}, not {c.hostname!r}")
        if gid in self.state["tombstones"]:
            raise Reject("grant was already revoked/expired (replay)")
        if now >= exp:
            raise Reject("grant already expired")
        if now < nbf - CLOCK_SKEW:
            raise Reject("grant not valid yet")
        if exp - nbf > c.max_minutes * 60 + CLOCK_SKEW:
            raise Reject(f"duration exceeds local maximum of {c.max_minutes} min")
        allowed = [list(a) for a in c.allowed_commands]
        for cmd in cmds:  # LOCAL allow-list: even a signed grant cannot exceed it
            if cmd not in allowed:
                raise Reject(f"command not in local allow-list: {' '.join(cmd)}")
            if c.require_trusted_binaries:
                ok, why = binary_is_trusted(cmd[0])
                if not ok:
                    raise Reject(f"untrusted binary {cmd[0]}: {why}")
        if c.allowed_users and user not in c.allowed_users:
            raise Reject(f"user {user} not permitted on this host")
        try:
            pw = pwd.getpwnam(user)
        except KeyError:
            raise Reject(f"user {user} does not exist on this host")
        if pw.pw_uid < c.min_uid:
            raise Reject(f"refusing to grant to system account (uid {pw.pw_uid})")

    # ---------- apply / revoke ----------
    def _install(self, gid: str, text: str) -> str:
        d = self.cfg.sudoers_dir
        tmp = os.path.join(d, f".miftah-tmp-{secrets.token_hex(6)}")  # '.' => ignored by sudo
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o440)
        try:
            with os.fdopen(fd, "w") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, 0o440)
            r = subprocess.run([self.cfg.visudo, "-cf", tmp], capture_output=True, text=True)
            if r.returncode != 0:
                raise Reject("visudo rejected the rule: " + (r.stdout + r.stderr).strip()[:200])
            final = self._file(gid)
            os.replace(tmp, final)
            return final
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def apply(self, payload: dict, signature: str) -> None:
        gid = payload.get("grant_id", "?")
        try:
            self.verify_grant(payload, signature)
            text = render_sudoers(payload)
            existing = self.state["grants"].get(gid)
            if not (existing and os.path.exists(self._file(gid)) and sha256_file(self._file(gid)) == sha256_text(text)):
                self._install(gid, text)
            self.state["grants"][gid] = {"payload": payload, "signature": signature, "sha256": sha256_text(text),
                                         "applied_at": int(time.time())}
            self._ack(gid, "applied")
            self.log(f"APPLIED grant {gid[:8]} -> {payload['user']} : {len(payload['commands'])} command(s), "
                     f"expires in {int(payload['expires_at'] - time.time())}s")
        except Reject as e:
            self.log(f"REJECTED grant {gid[:8]}: {e}")
            self._ack(gid, "rejected", str(e))

    def _remove(self, gid: str, detail: str) -> None:
        f = self._file(gid)
        if os.path.exists(f):
            os.unlink(f)
        self.state["grants"].pop(gid, None)
        self.state["tombstones"][gid] = int(time.time())
        self._ack(gid, "removed", detail)
        self.log(f"REMOVED grant {gid[:8]} ({detail})")

    def revoke(self, payload: dict, signature: str) -> None:
        if (payload.get("type") != "revoke" or payload.get("host") != self.cfg.hostname
                or not crypto.verify_payload(self.pub, payload, signature)):
            self.log("ignored revoke with invalid signature/host")
            return
        gid = payload["grant_id"]
        if gid in self.state["grants"] or os.path.exists(self._file(gid)) or gid not in self.state["tombstones"]:
            self._remove(gid, f"revoked: {payload.get('reason', '')}")
        else:
            self._ack(gid, "removed", "already gone")

    def enforce_expiry(self, now: float | None = None) -> int:
        """Local, server-independent expiry: privileges end even if the network is down."""
        now, n = time.time() if now is None else now, 0
        for gid, g in list(self.state["grants"].items()):
            if now >= g["payload"]["expires_at"]:
                self._remove(gid, "expired (agent-local timer)")
                n += 1
        return n

    # ---------- drift detection ----------
    def scan(self) -> list[dict]:
        drift, c = [], self.cfg
        d = Path(c.sudoers_dir)
        seen_managed = set()
        for p in sorted(d.iterdir()) if d.is_dir() else []:
            if not p.is_file():
                continue
            if p.name.startswith(".miftah-tmp"):
                if time.time() - p.stat().st_mtime > 60:
                    p.unlink(missing_ok=True)
                continue
            if not p.name.startswith(PREFIX):
                continue
            gid = p.name[len(PREFIX):]
            seen_managed.add(gid)
            known = self.state["grants"].get(gid)
            if not known:
                item = {"kind": "unknown_managed_file", "file": p.name, "severity": "critical",
                        "detail": "a miftah-* sudoers file exists that this agent never applied"}
                if c.remediate:
                    p.unlink(missing_ok=True)
                    item["remediated"] = True
                    item["detail"] += " - REMOVED"
                drift.append(item)
            elif sha256_file(str(p)) != known["sha256"]:
                item = {"kind": "tampered_managed_file", "file": p.name, "severity": "critical",
                        "detail": "content differs from the signed grant"}
                if c.remediate:
                    try:
                        self._install(gid, render_sudoers(known["payload"]))
                        item["remediated"] = True
                        item["detail"] += " - RESTORED from signed grant"
                    except Exception as e:
                        item["detail"] += f" (restore failed: {e})"
                drift.append(item)
        for gid, g in list(self.state["grants"].items()):
            if gid not in seen_managed and time.time() < g["payload"]["expires_at"]:
                item = {"kind": "grant_file_missing", "file": PREFIX + gid, "severity": "warning",
                        "detail": "active grant file was deleted outside MIFTAH"}
                if c.remediate:
                    try:
                        self._install(gid, render_sudoers(g["payload"]))
                        item["remediated"] = True
                        item["detail"] += " - RESTORED"
                    except Exception as e:
                        item["detail"] += f" (restore failed: {e})"
                drift.append(item)
        # Non-MIFTAH sudo config: report-only (it belongs to the human admin).
        base, cur = self.state["baseline"], self._scan_unmanaged()
        for name, h in cur["files"].items():
            if name not in base["files"]:
                drift.append({"kind": "unauthorized_sudoers_file", "file": name, "severity": "critical",
                              "detail": "new sudoers file appeared outside MIFTAH (not removed automatically)"})
            elif base["files"][name] != h:
                drift.append({"kind": "sudoers_file_modified", "file": name, "severity": "critical",
                              "detail": "unmanaged sudoers file changed since baseline"})
        for name in base["files"]:
            if name not in cur["files"]:
                drift.append({"kind": "sudoers_file_removed", "file": name, "severity": "warning",
                              "detail": "baseline sudoers file was deleted"})
        if base["main"] != cur["main"]:
            drift.append({"kind": "sudoers_main_modified", "file": os.path.basename(c.sudoers_main),
                          "severity": "critical", "detail": "main sudoers file changed since baseline"})
        return drift

    # ---------- server sync ----------
    def sync_payload(self, drift: list[dict]) -> dict:
        return {"hostname": self.cfg.hostname, "agent_version": VERSION,
                "applied_grants": sorted(self.state["grants"]), "drift": drift,
                "acks": list(self.state["acks"])}

    def handle_response(self, resp: dict, sent_acks: int) -> None:
        del self.state["acks"][:sent_acks]  # server has them now
        self._save()
        for r in resp.get("revoke", []):
            self.revoke(r["payload"], r["signature"])
        for a in resp.get("apply", []):
            self.apply(a["payload"], a["signature"])

    def cycle(self, transport) -> None:
        """One full agent iteration. `transport(payload)->dict` talks to the server."""
        self.enforce_expiry()
        drift = self.scan()
        for dr in drift:
            self.log(f"DRIFT {dr['kind']} {dr['file']}: {dr['detail']}")
        body = self.sync_payload(drift)
        resp = transport(body)
        self.handle_response(resp, len(body["acks"]))
