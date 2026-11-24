"""Password hashing (scrypt) and bearer tokens (spec §6)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading

# scrypt parameters: N=2^14, r=8, p=1 (16 MiB, ~40 ms). Encoded into each hash so a later
# version can change them without breaking stored hashes.
_N, _R, _P = 2 ** 14, 8, 1
_DKLEN = 32
# Bound concurrent hashes: each takes 16 MiB and the container has 2 vCPU, so more in parallel
# only adds memory, not throughput.
_HASH_SLOTS = threading.BoundedSemaphore(4)

EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    with _HASH_SLOTS:
        dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P,
                            maxmem=64 * 1024 * 1024, dklen=_DKLEN)
    return "scrypt${}${}${}${}${}".format(
        _N, _R, _P,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(dk).decode("ascii"),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algo, n, r, p, salt_b64, dk_b64 = encoded.split("$")
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        want = base64.b64decode(dk_b64)
        with _HASH_SLOTS:
            got = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=int(n), r=int(r),
                                 p=int(p), maxmem=128 * 1024 * 1024, dklen=len(want))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, want)


def valid_hash(encoded) -> bool:
    if not isinstance(encoded, str):
        return False
    parts = encoded.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        int(parts[1]), int(parts[2]), int(parts[3])
        base64.b64decode(parts[4], validate=True)
        base64.b64decode(parts[5], validate=True)
    except (ValueError, TypeError):
        return False
    return True


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    """Tokens are stored only as their SHA-256 digest."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def email_key(email: str) -> str:
    """Emails are unique case-insensitively."""
    return email.strip().lower()


def bearer_token(header: str | None) -> str | None:
    if not header:
        return None
    parts = header.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    tok = parts[1].strip()
    return tok or None
