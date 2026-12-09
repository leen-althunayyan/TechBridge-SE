"""SecurityUtils: salted PBKDF2-HMAC-SHA256 password hashing (C-06, FR-M1-07, NFR-SEC-01 to 05).

* 16-byte random salt per password from :mod:`secrets`.
* Optional pepper read from Streamlit secrets and appended before hashing.
* At least 100,000 iterations (TechBridge uses 210,000); the count is stored per user.
* Constant-time comparison with :func:`hmac.compare_digest`.

Nothing in this module logs or returns a plain-text password.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

import config


@dataclass(frozen=True)
class PasswordHash:
    """A stored password: 64-hex digest, 32-hex salt and the iteration count."""

    hash_hex: str
    salt_hex: str
    iterations: int


class SecurityUtils:
    """Password hashing and verification."""

    @staticmethod
    def _derive(password: str, salt: bytes, iterations: int, pepper: str) -> bytes:
        return hashlib.pbkdf2_hmac(
            config.PBKDF2_ALGORITHM, (password + pepper).encode("utf-8"), salt, iterations
        )

    @classmethod
    def hash_password(cls, password: str, *, iterations: int | None = None,
                      pepper: str | None = None) -> PasswordHash:
        """Hash ``password`` with a fresh random salt."""
        iterations = iterations or config.PBKDF2_ITERATIONS
        pepper = config.get_pepper() if pepper is None else pepper
        salt = secrets.token_bytes(config.SALT_BYTES)
        digest = cls._derive(password, salt, iterations, pepper)
        return PasswordHash(digest.hex(), salt.hex(), iterations)

    @classmethod
    def verify_password(cls, password: str, stored: PasswordHash, *, pepper: str | None = None) -> bool:
        """Return True when ``password`` matches ``stored`` (constant-time comparison)."""
        pepper = config.get_pepper() if pepper is None else pepper
        try:
            salt = bytes.fromhex(stored.salt_hex)
            expected = bytes.fromhex(stored.hash_hex)
        except ValueError:
            return False
        candidate = cls._derive(password, salt, int(stored.iterations), pepper)
        return hmac.compare_digest(candidate, expected)

    @staticmethod
    def new_token() -> str:
        """Random token, used for view counting (one count per opening of a detail view)."""
        return secrets.token_hex(8)
