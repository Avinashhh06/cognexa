"""Institution and Platform Administrator endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, status
from pydantic import Field

from app.models import RoleName
from app.schemas.auth import UserResponse
from app.schemas.common import RequestModel, ResponseModel
from app.security.deps import CurrentUser, DbSession, require_roles
from app.services.admin import AdminService

router = APIRouter(prefix="/admin", tags=["admin"])


class InstitutionCreateRequest(RequestModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=100, pattern="^[a-z0-9-]+$")


class InstitutionResponse(ResponseModel):
    id: uuid.UUID
    name: str
    slug: str
    is_active: bool
    created_at: datetime


class ClassCreateRequest(RequestModel):
    institution_id: uuid.UUID
    name: str = Field(min_length=2, max_length=200)
    teacher_id: uuid.UUID | None = None
    academic_year: str | None = None


class ClassResponse(ResponseModel):
    id: uuid.UUID
    institution_id: uuid.UUID
    teacher_id: uuid.UUID | None
    name: str
    academic_year: str | None
    created_at: datetime


class EnrollRequest(RequestModel):
    student_id: uuid.UUID


class EnrollmentResponse(ResponseModel):
    id: uuid.UUID
    class_id: uuid.UUID
    student_id: uuid.UUID


class AssignRoleRequest(RequestModel):
    role: RoleName


@router.get(
    "/overview",
    dependencies=[Depends(require_roles(RoleName.INSTITUTION_ADMIN, RoleName.PLATFORM_ADMIN))],
)
def platform_overview(db: DbSession):
    return AdminService.platform_overview(db)


@router.get("/institutions", response_model=list[InstitutionResponse])
def list_institutions(user: CurrentUser, db: DbSession):
    return AdminService.list_institutions(db, user)


@router.post(
    "/institutions",
    response_model=InstitutionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(RoleName.PLATFORM_ADMIN))],
)
def create_institution(body: InstitutionCreateRequest, db: DbSession):
    return AdminService.create_institution(db, name=body.name, slug=body.slug)


@router.get("/classes", response_model=list[ClassResponse])
def list_classes(user: CurrentUser, db: DbSession):
    return AdminService.list_classes(db, user)


@router.post("/classes", response_model=ClassResponse, status_code=status.HTTP_201_CREATED)
def create_class(body: ClassCreateRequest, user: CurrentUser, db: DbSession):
    return AdminService.create_class(
        db,
        user,
        institution_id=body.institution_id,
        name=body.name,
        teacher_id=body.teacher_id,
        academic_year=body.academic_year,
    )


@router.post("/classes/{class_id}/enroll", response_model=EnrollmentResponse, status_code=status.HTTP_201_CREATED)
def enroll_student(class_id: uuid.UUID, body: EnrollRequest, user: CurrentUser, db: DbSession):
    return AdminService.enroll_student(db, user, class_id=class_id, student_id=body.student_id)


@router.get("/users", response_model=list[UserResponse])
def list_users(user: CurrentUser, db: DbSession):
    return AdminService.list_users(db, user)


@router.post(
    "/users/{user_id}/roles",
    response_model=UserResponse,
    dependencies=[Depends(require_roles(RoleName.PLATFORM_ADMIN))],
)
def assign_role(user_id: uuid.UUID, body: AssignRoleRequest, db: DbSession):
    return AdminService.assign_role(db, user_id=user_id, role_name=body.role)
