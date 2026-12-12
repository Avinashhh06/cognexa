"""FastAPI auth dependencies: current user, RBAC."""
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AuthenticationError, PermissionDeniedError
from app.database import get_db
from app.models import User
from app.models.enums import RoleName
from app.security.tokens import decode_token

_bearer = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(db: DbSession, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> User:
    if creds is None:
        raise AuthenticationError("Missing bearer token")
    data = decode_token(creds.credentials, "access")
    import uuid
    user = db.get(User, uuid.UUID(data["sub"]))
    if user is None or not user.is_active:
        raise AuthenticationError("User not found or inactive")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*allowed: RoleName):
    """Dependency factory. Platform admin always passes."""
    names = {r.value for r in allowed} | {RoleName.PLATFORM_ADMIN.value}

    def _dep(user: CurrentUser) -> User:
        if not names.intersection(user.role_names):
            raise PermissionDeniedError("Insufficient role")
        return user
    return _dep


def has_role(user: User, *roles: RoleName) -> bool:
    return bool({r.value for r in roles}.intersection(user.role_names))
