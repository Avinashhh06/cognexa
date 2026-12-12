"""User and token persistence."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RefreshToken, Role, User, UserRole


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    def by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email.lower()))

    def role(self, name: str) -> Role:
        r = self.db.scalar(select(Role).where(Role.name == name))
        if r is None:
            raise LookupError(f"Role {name} not seeded")
        return r

    def create(self, email: str, full_name: str, password_hash: str, role_names: list[str]) -> User:
        user = User(email=email.lower(), full_name=full_name, password_hash=password_hash)
        self.db.add(user)
        self.db.flush()
        for name in role_names:
            self.db.add(UserRole(user_id=user.id, role_id=self.role(name).id))
        self.db.flush()
        self.db.refresh(user)
        return user

    def add_refresh(self, user_id, token_hash, expires_at, created_at) -> RefreshToken:
        rt = RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at, created_at=created_at)
        self.db.add(rt)
        self.db.flush()
        return rt

    def refresh_by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))

    def revoke_all_refresh(self, user_id: uuid.UUID, at) -> None:
        for rt in self.db.scalars(select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))):
            rt.revoked_at = at
