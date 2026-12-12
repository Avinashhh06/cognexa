"""Registration, login, refresh rotation, logout."""
from datetime import UTC

from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.errors import AuthenticationError, ConflictError, PermissionDeniedError
from app.models import LearnerProfile, User
from app.repositories.users import UserRepository
from app.schemas.auth import TokenPair, UserCreate
from app.security.passwords import hash_password, verify_password
from app.security.ratelimit import login_limiter
from app.security.tokens import create_access_token, create_refresh_token, decode_token, hash_jti, now
from app.services.audit import audit

_DUMMY_HASH = hash_password("dummy-password-for-timing-1")


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)

    def register(self, data: UserCreate, ip: str | None = None) -> User:
        s = get_settings()
        if data.role == "teacher" and not s.allow_self_register_teacher:
            raise PermissionDeniedError("Teacher accounts must be provisioned by an administrator")
        if self.users.by_email(data.email):
            raise ConflictError("Email already registered")
        user = self.users.create(data.email, data.full_name, hash_password(data.password), [data.role])
        if data.role == "student":
            self.db.add(LearnerProfile(user_id=user.id))
        audit(self.db, "auth.register", user.id, "user", user.id, ip)
        return user

    def _issue(self, user: User) -> TokenPair:
        refresh, exp, jti = create_refresh_token(user.id)
        self.users.add_refresh(user.id, hash_jti(jti), exp, now())
        return TokenPair(access_token=create_access_token(user.id), refresh_token=refresh,
                         expires_in=get_settings().access_token_ttl_minutes * 60)

    def login(self, email: str, password: str, ip: str | None = None) -> TokenPair:
        login_limiter.hit(f"login:{ip}:{email.lower()}", get_settings().rate_limit_login_per_minute)
        user = self.users.by_email(email)
        ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
        if not user or not ok or not user.is_active:
            audit(self.db, "auth.login_failed", None, "user", None, ip, {"email_domain": email.split("@")[-1]})
            self.db.commit()  # persist failure audit despite the raised error
            raise AuthenticationError("Invalid email or password")
        user.last_login_at = now()
        audit(self.db, "auth.login", user.id, "user", user.id, ip)
        return self._issue(user)

    def refresh(self, refresh_token: str, ip: str | None = None) -> TokenPair:
        data = decode_token(refresh_token, "refresh")
        rec = self.users.refresh_by_hash(hash_jti(data["jti"]))
        if rec is None:
            raise AuthenticationError("Unknown refresh token")
        if rec.revoked_at is not None:
            # reuse of a rotated/revoked token => assume theft, kill the whole family
            self.users.revoke_all_refresh(rec.user_id, now())
            audit(self.db, "auth.refresh_reuse_detected", rec.user_id, "user", rec.user_id, ip)
            self.db.commit()
            raise AuthenticationError("Refresh token reuse detected; please log in again")
        if _aware(rec.expires_at) < now():
            raise AuthenticationError("Refresh token expired")
        user = self.users.get(rec.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User not found or inactive")
        rec.revoked_at = now()
        return self._issue(user)

    def logout(self, refresh_token: str, user: User) -> None:
        data = decode_token(refresh_token, "refresh")
        rec = self.users.refresh_by_hash(hash_jti(data["jti"]))
        if rec is not None and rec.user_id == user.id and rec.revoked_at is None:
            rec.revoked_at = now()
        audit(self.db, "auth.logout", user.id, "user", user.id)
