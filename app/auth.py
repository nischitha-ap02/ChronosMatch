"""Password hashing, role names, and cookie-session helpers."""

import hashlib
import hmac
import secrets
from enum import Enum

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError


SESSION_COOKIE = "chronosmatch_session"
ADMIN_SESSION_COOKIE = "chronosmatch_admin_session"
SESSION_MAX_AGE_SECONDS = 8 * 60 * 60
_SCRYPT_N = 1 << 14
_PASSWORD_HASHER = PasswordHasher()


class UserRole(str, Enum):
    CUSTOMER = "CUSTOMER"
    ADMIN = "ADMIN"


def hash_password(password: str) -> str:
    """Create a salted Argon2id password hash."""
    return _PASSWORD_HASHER.hash(password)


def _verify_legacy_scrypt(password: str, encoded_hash: str) -> bool:
    """Verify only scrypt hashes emitted by the previous ChronosMatch release."""
    try:
        algorithm, n_value, r_value, p_value, salt_hex, digest_hex = encoded_hash.split("$")
        if (
            algorithm != "scrypt"
            or int(n_value) != _SCRYPT_N
            or int(r_value) != 8
            or int(p_value) != 1
            or len(bytes.fromhex(salt_hex)) != 16
            or len(bytes.fromhex(digest_hex)) != 64
        ):
            return False
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=_SCRYPT_N,
            r=8,
            p=1,
            dklen=64,
            maxmem=64 * 1024 * 1024,
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a current Argon2id hash or a supported legacy scrypt hash."""
    if not isinstance(password, str) or not isinstance(encoded_hash, str):
        return False
    if encoded_hash.startswith("$argon2"):
        try:
            return _PASSWORD_HASHER.verify(encoded_hash, password)
        except (VerificationError, ValueError, TypeError):
            return False
    if encoded_hash.startswith("scrypt$"):
        return _verify_legacy_scrypt(password, encoded_hash)
    return False


def verify_password_and_update(password: str, encoded_hash: str) -> tuple[bool, str | None]:
    """Verify a password and return a replacement hash when the stored format is old."""
    if not verify_password(password, encoded_hash):
        return False, None
    if encoded_hash.startswith("scrypt$") or _PASSWORD_HASHER.check_needs_rehash(encoded_hash):
        return True, hash_password(password)
    return True, None


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
