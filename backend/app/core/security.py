import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import Unauthorized

_hasher = PasswordHasher()
_ALGORITHM = "HS256"
# Verified against when an account does not exist, so response time does not reveal it.
_DUMMY_HASH = _hasher.hash("resumeranker-timing-equaliser")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
        return password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_problem(password: str) -> str | None:
    if len(password) < 10:
        return "Use at least 10 characters."
    if len(password) > 128:
        return "Use at most 128 characters."
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return "Include at least one letter and one number."
    return None


def create_access_token(user_id: uuid.UUID, role: str, token_version: int) -> tuple[str, int]:
    settings = get_settings()
    lifetime = timedelta(minutes=settings.access_token_minutes)
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "role": role,
            "ver": token_version,
            "type": "access",
            "iat": now,
            "exp": now + lifetime,
        },
        settings.secret_key,
        algorithm=_ALGORITHM,
    )
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token,
            get_settings().secret_key,
            algorithms=[_ALGORITHM],
            options={"require": ["exp", "sub", "ver", "type"]},
        )
    except jwt.PyJWTError as exc:
        raise Unauthorized("Your session has expired. Please sign in again.") from exc
    if payload["type"] != "access":
        raise Unauthorized("Invalid token.")
    return payload


def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Refresh, reset and verification tokens are stored only as SHA-256 digests."""
    return hashlib.sha256(token.encode()).hexdigest()
