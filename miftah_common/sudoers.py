"""Strict validation + rendering of sudoers rules.

Design rule: a grant can only ever become ONE fixed rule of the form
    <user> ALL = (<runas>) NOPASSWD: /abs/path arg1 arg2, ...
No wildcards, no ALL command, no shells, no free-form text. Anything outside
this tiny grammar is rejected *before* a single byte is written to disk.
"""
from __future__ import annotations

import hashlib
import os
import re
import stat

USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,62}$")
GRANT_ID_RE = re.compile(r"^[0-9a-f]{32}$")
PATH_RE = re.compile(r"^/[A-Za-z0-9_./+-]+$")
# No space, quote, backslash, * ? [ ] , : = # ! $ ( ) ; | & < > - all of them
# are special to sudoers or to a shell, so none can appear in an argument.
ARG_RE = re.compile(r"^[A-Za-z0-9_.@+/-]+$")

# Binaries that give a shell / arbitrary code execution / file write by design.
FORBIDDEN_BINARIES = {
    "sh", "bash", "dash", "zsh", "ksh", "csh", "tcsh", "fish", "busybox",
    "python", "python2", "python3", "perl", "ruby", "php", "node", "lua", "awk",
    "gawk", "mawk", "sed", "vi", "vim", "nvim", "view", "nano", "ed", "emacs",
    "less", "more", "most", "man", "pager", "find", "xargs", "env", "nohup",
    "su", "sudo", "doas", "pkexec", "script", "screen", "tmux", "ssh", "scp",
    "nc", "ncat", "netcat", "socat", "gdb", "strace", "ltrace", "tee", "dd",
    "cp", "mv", "ln", "chmod", "chown", "rsync", "tar", "zip", "unzip", "wget",
    "curl", "mount", "umount", "visudo", "sudoedit", "systemd-run", "unshare",
    "nsenter", "chroot", "taskset", "ionice", "nice", "time", "timeout", "watch",
}
RESERVED_USERS = {"root"}


class ValidationError(ValueError):
    pass


def validate_user(user: str) -> str:
    if not isinstance(user, str) or not USER_RE.match(user) or user in RESERVED_USERS:
        raise ValidationError(f"invalid or reserved linux user: {user!r}")
    return user


def validate_run_as(run_as: str) -> str:
    if not isinstance(run_as, str) or not USER_RE.match(run_as):
        raise ValidationError(f"invalid run_as user: {run_as!r}")
    return run_as


def validate_hostname(host: str) -> str:
    if not isinstance(host, str) or not HOST_RE.match(host):
        raise ValidationError(f"invalid hostname: {host!r}")
    return host


def validate_grant_id(gid: str) -> str:
    if not isinstance(gid, str) or not GRANT_ID_RE.match(gid):
        raise ValidationError("invalid grant id")
    return gid


def validate_argv(argv) -> list[str]:
    if not isinstance(argv, (list, tuple)) or not argv or len(argv) > 16:
        raise ValidationError("command must be a non-empty argv list (max 16 items)")
    if not all(isinstance(a, str) for a in argv):
        raise ValidationError("argv items must be strings")
    path = argv[0]
    if not PATH_RE.match(path) or ".." in path.split("/") or "//" in path:
        raise ValidationError(f"command must be a clean absolute path: {path!r}")
    base = os.path.basename(path)
    if base in FORBIDDEN_BINARIES or re.match(r"^(python|perl|ruby|php|lua)[0-9.]*$", base):
        raise ValidationError(f"binary is forbidden (shell/interpreter/escape-capable): {base}")
    for a in argv[1:]:
        if len(a) > 200 or not ARG_RE.match(a):
            raise ValidationError(f"illegal character or empty argument: {a!r}")
    return list(argv)


def command_line(argv) -> str:
    argv = validate_argv(argv)
    # In sudoers, a command with NO args allows ANY args. A literal "" pins it
    # to "no arguments at all".
    return " ".join(argv) if len(argv) > 1 else f'{argv[0]} ""'


def render_sudoers(payload: dict) -> str:
    user = validate_user(payload["user"])
    run_as = validate_run_as(payload.get("run_as", "root"))
    gid = validate_grant_id(payload["grant_id"])
    cmds = payload["commands"]
    if not cmds or len(cmds) > 8:
        raise ValidationError("a grant must contain 1-8 commands")
    lines = ", ".join(command_line(c) for c in cmds)
    return (
        f"# MIFTAH managed grant {gid} - DO NOT EDIT (agent verifies the hash)\n"
        f"# expires_at(epoch)={int(payload['expires_at'])}\n"
        f"{user} ALL = ({run_as}) NOPASSWD: {lines}\n"
    )


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def binary_is_trusted(path: str) -> tuple[bool, str]:
    """The binary must exist, be root-owned and not writable by group/other,
    otherwise a sudo rule on it is a trivial privilege escalation."""
    try:
        real = os.path.realpath(path)
        st = os.stat(real)
    except OSError:
        return False, "binary does not exist"
    if not stat.S_ISREG(st.st_mode):
        return False, "not a regular file"
    if st.st_uid != 0:
        return False, "binary not owned by root"
    if st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return False, "binary is group/world writable"
    if not st.st_mode & stat.S_IXUSR:
        return False, "binary not executable"
    return True, "ok"
