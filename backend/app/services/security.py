from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from app.config import get_settings
from app.database.models import User


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    return base64.urlsafe_b64decode((data + "=" * (-len(data) % 4)).encode("ascii"))


def _legacy_pbkdf2_verify(password: str, stored_hash: str) -> bool:
    try:
        algorithm, rounds, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), _b64url_decode(salt_b64), int(rounds))
        return hmac.compare_digest(actual, _b64url_decode(digest_b64))
    except (ValueError, TypeError):
        return False


def hash_password(password: str) -> str:
    from argon2 import PasswordHasher

    return PasswordHasher(time_cost=3, memory_cost=65_536, parallelism=4).hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    if stored_hash.startswith("pbkdf2_sha256$"):
        return _legacy_pbkdf2_verify(password, stored_hash)
    try:
        from argon2 import PasswordHasher
        from argon2.exceptions import InvalidHashError, VerificationError

        return PasswordHasher().verify(stored_hash, password)
    except (VerificationError, InvalidHashError, ValueError):
        return False


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str
    refresh_jti: str
    access_expires_at: datetime
    refresh_expires_at: datetime


def _encode_token(
    user: User,
    token_type: Literal["access", "refresh"],
    expires_at: datetime,
    jti: str,
) -> str:
    import jwt

    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": str(user.id),
        "typ": token_type,
        "jti": jti,
        "iat": now,
        "nbf": now,
        "exp": expires_at,
    }
    secret = settings.jwt_secret if token_type == "access" else settings.jwt_refresh_secret  # noqa: S105
    return jwt.encode(payload, secret, algorithm="HS256")


def create_token_pair(user: User) -> TokenPair:
    settings = get_settings()
    now = datetime.now(UTC)
    access_expires = now + timedelta(minutes=settings.access_token_minutes)
    refresh_expires = now + timedelta(days=settings.refresh_token_days)
    refresh_jti = secrets.token_urlsafe(32)
    return TokenPair(
        access_token=_encode_token(user, "access", access_expires, secrets.token_urlsafe(18)),
        refresh_token=_encode_token(user, "refresh", refresh_expires, refresh_jti),
        refresh_jti=refresh_jti,
        access_expires_at=access_expires,
        refresh_expires_at=refresh_expires,
    )


def create_access_token(user: User) -> str:
    """Compatibility helper for older API clients."""
    return create_token_pair(user).access_token


def decode_token(token: str, expected_type: Literal["access", "refresh"]) -> dict[str, Any] | None:
    import jwt

    settings = get_settings()
    secret = settings.jwt_secret if expected_type == "access" else settings.jwt_refresh_secret
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["exp", "iat", "nbf", "sub", "jti", "typ"]},
        )
        return payload if payload.get("typ") == expected_type else None
    except jwt.PyJWTError:
        return None


def decode_access_token(token: str) -> dict[str, Any] | None:
    return decode_token(token, "access")


def generate_api_key() -> tuple[str, str]:
    settings = get_settings()
    token = f"{settings.api_key_prefix}_{secrets.token_urlsafe(36)}"
    return token, hash_secret(token)


def hash_secret(value: str) -> str:
    settings = get_settings()
    return hmac.new(settings.api_key_pepper.encode(), value.encode(), hashlib.sha256).hexdigest()


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)
