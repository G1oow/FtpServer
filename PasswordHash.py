"""Password hashing helpers with legacy configuration compatibility."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_SALT_BYTES = 16
SCRYPT_DKLEN = 32
SCRYPT_PREFIX = f"SCRYPT$1${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}$"
LEGACY_PREFIX = "ENCRY"
LEGACY_SALT = "JARK006_FTP_SERVER_SALT"


def legacy_sha256(password: str) -> str:
    """Return the old fixed-salt SHA-256 representation used by existing configs."""
    if not password:
        return ""
    digest = hashlib.sha256((password + LEGACY_SALT).encode("utf-8")).hexdigest().upper()
    return LEGACY_PREFIX + digest


def hash_password(password: str) -> str:
    """Hash a password with scrypt and a random per-password salt."""
    if not password:
        return ""
    salt = secrets.token_bytes(SCRYPT_SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    salt_text = base64.b64encode(salt).decode("ascii")
    digest_text = base64.b64encode(digest).decode("ascii")
    return f"{SCRYPT_PREFIX}{salt_text}${digest_text}"


def verify_password(password: str, stored: str) -> bool:
    """Verify a plaintext password against a scrypt, legacy, or plaintext value."""
    if not stored:
        return password == ""
    if stored.startswith(LEGACY_PREFIX):
        return hmac.compare_digest(legacy_sha256(password), stored)
    if stored.startswith("SCRYPT$"):
        try:
            parts = stored.split("$")
            if (
                len(parts) != 7
                or parts[0] != "SCRYPT"
                or parts[1] != "1"
                or (int(parts[2]), int(parts[3]), int(parts[4]))
                != (SCRYPT_N, SCRYPT_R, SCRYPT_P)
            ):
                return False
            salt = base64.b64decode(parts[5], validate=True)
            expected = base64.b64decode(parts[6], validate=True)
            actual = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=SCRYPT_N,
                r=SCRYPT_R,
                p=SCRYPT_P,
                dklen=SCRYPT_DKLEN,
            )
            return hmac.compare_digest(actual, expected)
        except (ValueError, TypeError):
            return False
    return hmac.compare_digest(password.encode("utf-8"), stored.encode("utf-8"))


def needs_rehash(stored: str) -> bool:
    """Return True when a stored value is not in the current scrypt format."""
    return bool(stored) and not stored.startswith(SCRYPT_PREFIX)
