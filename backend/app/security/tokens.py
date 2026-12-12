"""JWT access/refresh tokens. Refresh tokens are rotated and tracked server-side by hashed jti."""
import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings
from app.core.errors import AuthenticationError


def now() -> datetime:
    return datetime.now(UTC)


def hash_jti(jti: str) -> str:
    return hashlib.sha256(jti.encode()).hexdigest()


def _encode(sub: str, kind: str, ttl: timedelta, jti: str | None = None) -> tuple[str, datetime, str]:
    s = get_settings()
    exp = now() + ttl
    jti = jti or uuid.uuid4().hex
    token = jwt.encode({"sub": sub, "typ": kind, "jti": jti, "iat": now(), "exp": exp}, s.jwt_secret_key, algorithm=s.jwt_algorithm)
    return token, exp, jti


def create_access_token(user_id: uuid.UUID) -> str:
    return _encode(str(user_id), "access", timedelta(minutes=get_settings().access_token_ttl_minutes))[0]


def create_refresh_token(user_id: uuid.UUID) -> tuple[str, datetime, str]:
    return _encode(str(user_id), "refresh", timedelta(days=get_settings().refresh_token_ttl_days))


def decode_token(token: str, expected_type: str) -> dict:
    s = get_settings()
    try:
        data = jwt.decode(token, s.jwt_secret_key, algorithms=[s.jwt_algorithm], options={"require": ["exp", "sub", "typ", "jti"]})
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired token") from exc
    if data["typ"] != expected_type:
        raise AuthenticationError("Wrong token type")
    return data
