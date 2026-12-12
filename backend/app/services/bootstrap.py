"""Idempotent seed of reference data (roles)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Role
from app.models.enums import RoleName

DESCRIPTIONS = {
    RoleName.STUDENT: "Learner", RoleName.TEACHER: "Teacher / instructor",
    RoleName.INSTITUTION_ADMIN: "Institution administrator", RoleName.PLATFORM_ADMIN: "Platform administrator",
}


def ensure_roles(db: Session) -> None:
    existing = set(db.scalars(select(Role.name)))
    for r in RoleName:
        if r.value not in existing:
            db.add(Role(name=r.value, description=DESCRIPTIONS[r]))
    db.flush()
