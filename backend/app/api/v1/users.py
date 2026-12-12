import uuid

from fastapi import APIRouter

from app.core.errors import NotFoundError
from app.schemas.auth import UserResponse, UserUpdate
from app.security.deps import CurrentUser, DbSession
from app.services import access
from app.models import User
from app.services.audit import audit

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
def get_me(user: CurrentUser):
    return user


@router.patch("/me", response_model=UserResponse)
def update_me(body: UserUpdate, user: CurrentUser, db: DbSession):
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(user, k, v)
    audit(db, "user.update", user.id, "user", user.id)
    db.flush()
    return user


@router.get("/{user_id}", response_model=UserResponse)
def get_user(user_id: uuid.UUID, actor: CurrentUser, db: DbSession):
    target = db.get(User, user_id)
    if target is None or not access.can_view_user(db, actor, user_id):
        raise NotFoundError("User not found")
    return target
