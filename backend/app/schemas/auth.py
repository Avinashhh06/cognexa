import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.schemas.common import RequestModel, ResponseModel


class UserCreate(RequestModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    role: Literal["student", "teacher"] = "student"  # teacher only if ALLOW_SELF_REGISTER_TEACHER

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()

    @field_validator("password")
    @classmethod
    def _strength(cls, v: str) -> str:
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
            raise ValueError("Password must contain letters and digits")
        return v


class UserLogin(RequestModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class RefreshRequest(RequestModel):
    refresh_token: str


class TokenPair(ResponseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int  # seconds, access token


class UserResponse(ResponseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    roles: list[str] = Field(validation_alias="role_names")
    is_active: bool
    created_at: datetime


class UserUpdate(RequestModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
