"""Production-safe, idempotent script to provision the initial teacher and institution.

Reads the database connection from COGNEXA application settings, creates or reuses
an Institution, creates or reuses the teacher User with the global 'teacher' role,
and creates a Membership linking that teacher to the institution with role='teacher'.

Run in the Render backend shell (or inside the backend container):
    python scripts/provision_initial_teacher.py
"""
from __future__ import annotations

import getpass
import re
import sys
import uuid
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select

# Ensure `app` package is importable when executed directly as `python scripts/provision_initial_teacher.py`
_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.database.session import get_session_factory
from app.models import Institution, Membership, RoleName, UserRole
from app.repositories.users import UserRepository
from app.schemas.auth import UserCreate
from app.security.passwords import hash_password
from app.services.bootstrap import ensure_roles

_SLUG_RE = re.compile(r"^[a-z0-9-]+$")


def _prompt_inputs() -> tuple[str, str, UserCreate]:
    inst_name = input("Institution name (2-200 chars): ").strip()
    if not (2 <= len(inst_name) <= 200):
        raise ValueError("Institution name must be between 2 and 200 characters.")

    inst_slug = input("Institution slug (lowercase letters, digits, hyphens, 2-100 chars): ").strip()
    if not (2 <= len(inst_slug) <= 100) or not _SLUG_RE.fullmatch(inst_slug):
        raise ValueError("Institution slug must be 2-100 characters matching ^[a-z0-9-]+$.")

    full_name = input("Teacher full name: ").strip()
    email = input("Teacher email: ").strip()
    password = getpass.getpass("Teacher password (min 10 chars, letters + digits): ")
    confirm = getpass.getpass("Confirm teacher password: ")
    if password != confirm:
        raise ValueError("Passwords do not match.")

    try:
        teacher_input = UserCreate(
            email=email,
            full_name=full_name,
            password=password,
            role="teacher",
        )
    except ValidationError as exc:
        raise ValueError(f"Invalid teacher input: {exc.errors()[0]['msg']}") from exc

    return inst_name, inst_slug, teacher_input


def _ensure_membership(db, *, user_id: uuid.UUID, institution_id: uuid.UUID, role: str) -> str:
    existing = db.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.institution_id == institution_id,
        )
    )
    if existing is not None:
        if existing.role != role:
            raise RuntimeError(
                f"Membership role mismatch for user {user_id} in institution {institution_id}: "
                f"expected {role!r}, found {existing.role!r}."
            )
        return f"existing (role={existing.role})"
    db.add(Membership(user_id=user_id, institution_id=institution_id, role=role))
    db.flush()
    return f"created (role={role})"


def provision() -> int:
    try:
        inst_name, inst_slug, teacher_input = _prompt_inputs()
    except ValueError as exc:
        print(f"Aborted: {exc}", file=sys.stderr)
        return 1

    session_factory = get_session_factory()
    with session_factory() as db:
        try:
            ensure_roles(db)

            # 1. Get or create Institution safely (verify both slug and name without conflicts)
            by_slug = db.scalar(select(Institution).where(Institution.slug == inst_slug))
            by_name = db.scalar(select(Institution).where(Institution.name == inst_name))
            if by_slug is not None and by_name is not None and by_slug.id != by_name.id:
                raise RuntimeError(
                    f"Conflicting institutions found for slug {inst_slug!r} (id={by_slug.id}) "
                    f"and name {inst_name!r} (id={by_name.id})."
                )
            inst = by_slug or by_name
            if inst is None:
                inst = Institution(name=inst_name, slug=inst_slug, is_active=True)
                db.add(inst)
                db.flush()
                inst_status = "created"
            else:
                if inst.slug != inst_slug or inst.name != inst_name:
                    raise RuntimeError(
                        f"Institution mismatch for id={inst.id}: expected "
                        f"({inst_name!r}, {inst_slug!r}), got ({inst.name!r}, {inst.slug!r})."
                    )
                inst_status = "existing"

            # 2. Get or create Teacher (never overwrite existing password or remove existing roles)
            repo = UserRepository(db)
            teacher = repo.by_email(teacher_input.email)
            if teacher is None:
                teacher = repo.create(
                    teacher_input.email,
                    teacher_input.full_name,
                    hash_password(teacher_input.password),
                    [RoleName.TEACHER.value],
                )
                teacher_status = "created"
            else:
                teacher_role = repo.role(RoleName.TEACHER.value)
                has_teacher_role = db.scalar(
                    select(UserRole).where(
                        UserRole.user_id == teacher.id,
                        UserRole.role_id == teacher_role.id,
                    )
                )
                if has_teacher_role is None:
                    db.add(UserRole(user_id=teacher.id, role_id=teacher_role.id))
                    db.flush()
                teacher_status = "existing"

            # 3. Ensure teacher Membership on the Institution
            membership_status = _ensure_membership(
                db,
                user_id=teacher.id,
                institution_id=inst.id,
                role=RoleName.TEACHER.value,
            )

            inst_id = str(inst.id)
            inst_slug_out = inst.slug
            teacher_id = str(teacher.id)
            teacher_email = teacher.email

            db.commit()
        except Exception as exc:
            db.rollback()
            print(f"Provisioning failed and rolled back: {exc}", file=sys.stderr)
            return 1

    print("\nProvisioning succeeded:")
    print(f"  Institution ID     : {inst_id} ({inst_status})")
    print(f"  Institution Slug   : {inst_slug_out}")
    print(f"  Teacher ID         : {teacher_id} ({teacher_status})")
    print(f"  Teacher Email      : {teacher_email}")
    print(f"  Teacher Membership : {membership_status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(provision())
