"""Institution, class, enrollment, role management, and platform health/analytics service."""
from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.models import (
    AgentRun,
    Assignment,
    ClassEnrollment,
    Curriculum,
    Document,
    Institution,
    Membership,
    Role,
    RoleName,
    SchoolClass,
    Submission,
    User,
    UserRole,
)
from app.security.deps import has_role
from app.services.documents import get_rag_service


class AdminService:
    @staticmethod
    def create_institution(db: Session, *, name: str, slug: str) -> Institution:
        if db.scalar(select(Institution).where(Institution.slug == slug)):
            raise ConflictError("Institution slug already exists.")
        inst = Institution(name=name, slug=slug, is_active=True)
        db.add(inst)
        db.flush()
        db.refresh(inst)
        return inst

    @staticmethod
    def list_institutions(db: Session, user: User) -> list[Institution]:
        if has_role(user, RoleName.PLATFORM_ADMIN):
            return list(db.scalars(select(Institution).order_by(Institution.name)).all())
        inst_ids = list(db.scalars(select(Membership.institution_id).where(Membership.user_id == user.id)).all())
        if not inst_ids:
            return []
        return list(db.scalars(select(Institution).where(Institution.id.in_(inst_ids)).order_by(Institution.name)).all())

    @staticmethod
    def create_class(
        db: Session,
        user: User,
        *,
        institution_id: uuid.UUID,
        name: str,
        teacher_id: uuid.UUID | None = None,
        academic_year: str | None = None,
    ) -> SchoolClass:
        if not has_role(user, RoleName.PLATFORM_ADMIN, RoleName.INSTITUTION_ADMIN, RoleName.TEACHER):
            raise PermissionDeniedError("Not authorized to create classes.")
        if not db.get(Institution, institution_id):
            raise NotFoundError("Institution not found.")
        cls = SchoolClass(
            institution_id=institution_id,
            name=name,
            teacher_id=teacher_id or user.id,
            academic_year=academic_year,
        )
        db.add(cls)
        db.flush()
        db.refresh(cls)
        return cls

    @staticmethod
    def list_classes(db: Session, user: User) -> list[SchoolClass]:
        if has_role(user, RoleName.PLATFORM_ADMIN):
            return list(db.scalars(select(SchoolClass).order_by(SchoolClass.created_at.desc())).all())
        inst_ids = list(db.scalars(select(Membership.institution_id).where(Membership.user_id == user.id)).all())
        if has_role(user, RoleName.INSTITUTION_ADMIN) and inst_ids:
            return list(db.scalars(select(SchoolClass).where(SchoolClass.institution_id.in_(inst_ids))).all())
        if has_role(user, RoleName.TEACHER):
            return list(db.scalars(select(SchoolClass).where(SchoolClass.teacher_id == user.id)).all())
        cls_ids = list(db.scalars(select(ClassEnrollment.class_id).where(ClassEnrollment.student_id == user.id)).all())
        if not cls_ids:
            return []
        return list(db.scalars(select(SchoolClass).where(SchoolClass.id.in_(cls_ids))).all())

    @staticmethod
    def enroll_student(db: Session, user: User, *, class_id: uuid.UUID, student_id: uuid.UUID) -> ClassEnrollment:
        if not has_role(user, RoleName.PLATFORM_ADMIN, RoleName.INSTITUTION_ADMIN, RoleName.TEACHER):
            raise PermissionDeniedError("Not authorized to enroll students.")
        cls = db.get(SchoolClass, class_id)
        if not cls:
            raise NotFoundError("Class not found.")
        if not db.get(User, student_id):
            raise NotFoundError("Student not found.")
        existing = db.scalar(
            select(ClassEnrollment).where(ClassEnrollment.class_id == class_id, ClassEnrollment.student_id == student_id)
        )
        if existing:
            return existing
        enr = ClassEnrollment(class_id=class_id, student_id=student_id)
        db.add(enr)
        db.flush()
        db.refresh(enr)
        return enr

    @staticmethod
    def list_users(db: Session, user: User) -> list[User]:
        if has_role(user, RoleName.PLATFORM_ADMIN):
            return list(db.scalars(select(User).options(selectinload(User.roles)).order_by(User.created_at.desc())).all())
        if has_role(user, RoleName.INSTITUTION_ADMIN):
            inst_ids = list(db.scalars(select(Membership.institution_id).where(Membership.user_id == user.id)).all())
            if not inst_ids:
                return [user]
            user_ids = list(db.scalars(select(Membership.user_id).where(Membership.institution_id.in_(inst_ids))).all())
            return list(db.scalars(select(User).options(selectinload(User.roles)).where(User.id.in_(user_ids))).all())
        raise PermissionDeniedError("Not authorized to list users.")

    @staticmethod
    def assign_role(db: Session, *, user_id: uuid.UUID, role_name: RoleName) -> User:
        target = db.scalar(select(User).options(selectinload(User.roles)).where(User.id == user_id))
        if not target:
            raise NotFoundError("User not found.")
        role = db.scalar(select(Role).where(Role.name == role_name.value))
        if not role:
            role = Role(name=role_name.value)
            db.add(role)
            db.flush()
        existing = db.scalar(select(UserRole).where(UserRole.user_id == target.id, UserRole.role_id == role.id))
        if not existing:
            db.add(UserRole(user_id=target.id, role_id=role.id))
            db.flush()
        db.refresh(target)
        return target

    @staticmethod
    def platform_overview(db: Session) -> dict:
        import asyncio
        rag_health = {"ok": False}
        try:
            rag = get_rag_service()
            rag_health = asyncio.run(rag.health())
        except Exception as exc:
            rag_health = {"ok": False, "error": str(exc)}

        return {
            "counts": {
                "users": db.scalar(select(func.count(User.id))) or 0,
                "institutions": db.scalar(select(func.count(Institution.id))) or 0,
                "classes": db.scalar(select(func.count(SchoolClass.id))) or 0,
                "curricula": db.scalar(select(func.count(Curriculum.id))) or 0,
                "assignments": db.scalar(select(func.count(Assignment.id))) or 0,
                "submissions": db.scalar(select(func.count(Submission.id))) or 0,
                "documents": db.scalar(select(func.count(Document.id))) or 0,
                "agent_runs": db.scalar(select(func.count(AgentRun.id))) or 0,
            },
            "rag_status": rag_health,
            "llm_provider": "configured",
        }
