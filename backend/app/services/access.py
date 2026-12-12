"""Centralized authorization predicates (institution/class aware). Backend is the authority."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ClassEnrollment, Membership, SchoolClass, User
from app.models.enums import RoleName
from app.security.deps import has_role


def shares_institution(db: Session, a: uuid.UUID, b: uuid.UUID) -> bool:
    ia = set(db.scalars(select(Membership.institution_id).where(Membership.user_id == a)))
    ib = set(db.scalars(select(Membership.institution_id).where(Membership.user_id == b)))
    return bool(ia & ib)


def is_admin_over(db: Session, actor: User, target_user_id: uuid.UUID) -> bool:
    if has_role(actor, RoleName.PLATFORM_ADMIN):
        return True
    return has_role(actor, RoleName.INSTITUTION_ADMIN) and shares_institution(db, actor.id, target_user_id)


def teaches_student(db: Session, teacher_id: uuid.UUID, student_id: uuid.UUID) -> bool:
    q = (select(ClassEnrollment.class_id).join(SchoolClass, SchoolClass.id == ClassEnrollment.class_id)
         .where(SchoolClass.teacher_id == teacher_id, ClassEnrollment.student_id == student_id).limit(1))
    return db.scalar(q) is not None


def can_view_user(db: Session, actor: User, target_id: uuid.UUID) -> bool:
    if actor.id == target_id or is_admin_over(db, actor, target_id):
        return True
    return has_role(actor, RoleName.TEACHER) and teaches_student(db, actor.id, target_id)


def is_enrolled(db: Session, student_id: uuid.UUID, class_id: uuid.UUID) -> bool:
    return db.get(ClassEnrollment, (class_id, student_id)) is not None
