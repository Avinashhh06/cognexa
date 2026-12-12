from fastapi import APIRouter, Request, status

from app.schemas.auth import RefreshRequest, TokenPair, UserCreate, UserLogin, UserResponse
from app.security.deps import CurrentUser, DbSession
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _ip(req: Request) -> str | None:
    return req.client.host if req.client else None


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(body: UserCreate, req: Request, db: DbSession):
    return AuthService(db).register(body, _ip(req))


@router.post("/login", response_model=TokenPair)
def login(body: UserLogin, req: Request, db: DbSession):
    return AuthService(db).login(body.email, body.password, _ip(req))


@router.post("/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, req: Request, db: DbSession):
    return AuthService(db).refresh(body.refresh_token, _ip(req))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: RefreshRequest, user: CurrentUser, db: DbSession):
    AuthService(db).logout(body.refresh_token, user)


@router.get("/me", response_model=UserResponse)
def me(user: CurrentUser):
    return user
