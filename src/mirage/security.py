"""Password, token, and account-input helpers for MIRAGE."""

from __future__ import annotations

import hashlib
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

PASSWORD_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
DUMMY_PASSWORD_HASH = PASSWORD_HASHER.hash("MIRAGE dummy password used for timing equalization")
USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,31}$")


def normalize_username(username: str) -> str:
    value = username.strip().casefold()
    if not USERNAME_PATTERN.fullmatch(value):
        raise ValueError(
            "Username must be 3-32 characters using letters, numbers, dot, underscore, or hyphen."
        )
    return value


def validate_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")
    if len(password) > 128:
        raise ValueError("Password must be 128 characters or fewer.")
    if password.strip() != password or not password.strip():
        raise ValueError("Password cannot start or end with whitespace.")
    return password


def hash_password(password: str) -> str:
    return PASSWORD_HASHER.hash(validate_password(password))


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return PASSWORD_HASHER.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def username_hash(username: str) -> str:
    return hashlib.sha256(normalize_username(username).encode("utf-8")).hexdigest()
