from __future__ import annotations

import base64
import binascii
import hashlib
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

# Domain separation: a MIFTAH signature can never be confused with a
# signature produced for any other purpose with the same key.
DOMAIN = b"MIFTAH-JIT-v1\x00"


def canonical(obj) -> bytes:
    """Deterministic JSON encoding - the exact bytes that get signed."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def generate_private_pem() -> bytes:
    key = Ed25519PrivateKey.generate()
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def load_private_key(pem: bytes) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("not an Ed25519 private key")
    return key


def load_public_key(pem: bytes) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(pem)
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("not an Ed25519 public key")
    return key


def public_pem(priv: Ed25519PrivateKey) -> bytes:
    return priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def fingerprint(pub: Ed25519PublicKey) -> str:
    raw = pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16]


def sign_payload(priv: Ed25519PrivateKey, payload: dict) -> str:
    return base64.b64encode(priv.sign(DOMAIN + canonical(payload))).decode()


def verify_payload(pub: Ed25519PublicKey, payload: dict, signature_b64: str) -> bool:
    try:
        sig = base64.b64decode(signature_b64, validate=True)
        pub.verify(sig, DOMAIN + canonical(payload))
        return True
    except (InvalidSignature, binascii.Error, ValueError, TypeError):
        return False
