import pytest
from miftah_common import crypto
from miftah_common.sudoers import ValidationError, render_sudoers, validate_argv, validate_user, command_line

P = {"type": "grant", "grant_id": "a" * 32, "user": "bob", "commands": [["/usr/bin/id", "-u"]], "expires_at": 100}


def test_sign_verify_roundtrip():
    k = crypto.load_private_key(crypto.generate_private_pem())
    pub = crypto.load_public_key(crypto.public_pem(k))
    sig = crypto.sign_payload(k, P)
    assert crypto.verify_payload(pub, P, sig)


def test_any_tampering_breaks_signature():
    k = crypto.load_private_key(crypto.generate_private_pem())
    pub = k.public_key()
    sig = crypto.sign_payload(k, P)
    assert not crypto.verify_payload(pub, {**P, "user": "mallory"}, sig)
    assert not crypto.verify_payload(pub, {**P, "expires_at": 10**12}, sig)
    assert not crypto.verify_payload(pub, {**P, "commands": [["/usr/bin/id"]]}, sig)
    assert not crypto.verify_payload(pub, P, "not-base64!!")
    assert not crypto.verify_payload(pub, P, "")


def test_wrong_key_rejected():
    a = crypto.load_private_key(crypto.generate_private_pem())
    b = crypto.load_private_key(crypto.generate_private_pem())
    assert not crypto.verify_payload(b.public_key(), P, crypto.sign_payload(a, P))


@pytest.mark.parametrize("bad", [
    ["/bin/bash"], ["/usr/bin/python3", "-c", "x"], ["id"], ["/usr/bin/../bin/id"], ["/usr/bin/id", "-u; rm -rf /"],
    ["/usr/bin/id", "*"], ["/usr/bin/id", "a b"], ["ALL"], ["/usr/bin/vi"], ["/usr/bin/find", "/"], [],
    ["/usr/bin/id", "x,/bin/sh"], ["/usr/bin/id", "a=b"], ["/usr/bin/id", ""], ["/usr/bin/less", "/etc/passwd"],
    ["/usr/bin/env", "sh"], ["/usr/bin/id", "$(x)"], ["/usr/bin/id", "\\n"], "bash -c x",
])
def test_dangerous_commands_rejected(bad):
    with pytest.raises(ValidationError):
        validate_argv(bad)


@pytest.mark.parametrize("u", ["root", "Bob", "", "a b", "bob;x", "-x", "x" * 40])
def test_bad_users_rejected(u):
    with pytest.raises(ValidationError):
        validate_user(u)


def test_no_arg_command_is_pinned_to_zero_args():
    assert command_line(["/usr/bin/uptime"]) == '/usr/bin/uptime ""'


def test_rendered_rule_is_single_fixed_line():
    txt = render_sudoers({**P, "run_as": "root"})
    rule = [l for l in txt.splitlines() if not l.startswith("#")]
    assert rule == ["bob ALL = (root) NOPASSWD: /usr/bin/id -u"]
    assert "ALL = (root) NOPASSWD: ALL" not in txt
