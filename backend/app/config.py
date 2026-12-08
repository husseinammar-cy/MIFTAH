from __future__ import annotations
import os
import secrets
from pathlib import Path

from miftah_common import crypto

ROOT = Path(__file__).resolve().parents[2]


def database_url() -> str:
    return os.getenv("MIFTAH_DATABASE_URL", "postgresql+psycopg2://miftah:miftah_dev@localhost/miftah")


def data_dir() -> Path:
    d = Path(os.getenv("MIFTAH_DATA_DIR", ROOT / "data"))
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    return d


def signing_key():
    """Ed25519 private key. Generated once, stored 0600. Never leaves the server."""
    p = data_dir() / "signing_key.pem"
    if not p.exists():
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(crypto.generate_private_pem())
    return crypto.load_private_key(p.read_bytes())


def jwt_secret() -> str:
    env = os.getenv("MIFTAH_JWT_SECRET")
    if env:
        return env
    p = data_dir() / "jwt_secret"
    if not p.exists():
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    return p.read_text().strip()


JWT_TTL_SECONDS = 8 * 3600
REQUEST_TTL_SECONDS = 30 * 60        # a pending request dies if nobody decides
HOST_ONLINE_WINDOW = 30              # seconds since last agent sync
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 300
