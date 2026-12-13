"""AgentRun tracking, event logging, and TeacherReview approval service."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.models import (
    AgentEvent,
    AgentRun,
    Assignment,
    AssignmentStatus,
    Curriculum,
    CurriculumStatus,
    CurriculumVersion,
    ReviewDecision,
    RoleName,
    TeacherReview,
    User,
)
from app.security.deps import has_role


class AgentRunService:
    @staticmethod
    def create_run(db: Session, *, agent_name: str, requested_by: uuid.UUID | None, input_payload: dict) -> AgentRun:
        run = AgentRun(
            agent_name=agent_name,
            requested_by=requested_by,
            status="running",
            input_payload=input_payload,
            started_at=datetime.now(timezone.utc),
        )
        db.add(run)
        db.flush()
        return run

    @staticmethod
    def log_event(db: Session, run: AgentRun, *, event_type: str, data: dict) -> AgentEvent:
        seq = len(run.events) + 1 if run.events else 1
        ev = AgentEvent(
            run_id=run.id,
            sequence=seq,
            event_type=event_type,
            data=data,
            created_at=datetime.now(timezone.utc),
        )
        db.add(ev)
        db.flush()
        return ev

    @staticmethod
    def complete_run(
        db: Session,
        run: AgentRun,
        *,
        output_payload: dict,
        model: str | None = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
    ) -> AgentRun:
        run.status = "succeeded"
        run.output_payload = output_payload
        run.model = model
        run.prompt_tokens = prompt_tokens
        run.completion_tokens = completion_tokens
        run.finished_at = datetime.now(timezone.utc)
        db.flush()
        return run

    @staticmethod
    def fail_run(db: Session, run: AgentRun, *, error: str) -> AgentRun:
        run.status = "failed"
        run.error = error[:2000]
        run.finished_at = datetime.now(timezone.utc)
        db.flush()
        db.commit()  # persist failed status despite raised error
        return run

    @staticmethod
    def get_run(db: Session, user: User, run_id: uuid.UUID) -> AgentRun:
        run = db.scalar(select(AgentRun).options(selectinload(AgentRun.events)).where(AgentRun.id == run_id))
        if not run:
            raise NotFoundError("Agent run not found.")
        if not has_role(user, RoleName.PLATFORM_ADMIN, RoleName.INSTITUTION_ADMIN) and run.requested_by != user.id:
            raise NotFoundError("Agent run not found.")
        return run

    @staticmethod
    def list_runs(db: Session, user: User, *, limit: int = 50) -> list[AgentRun]:
        stmt = select(AgentRun).order_by(AgentRun.created_at.desc()).limit(limit)
        if not has_role(user, RoleName.PLATFORM_ADMIN, RoleName.INSTITUTION_ADMIN):
            stmt = stmt.where(AgentRun.requested_by == user.id)
        return list(db.scalars(stmt).all())


class TeacherReviewService:
    @staticmethod
    def review_curriculum(
        db: Session,
        user: User,
        *,
        curriculum_id: uuid.UUID,
        decision: ReviewDecision,
        comment: str | None = None,
    ) -> Curriculum:
        if not has_role(user, RoleName.TEACHER, RoleName.INSTITUTION_ADMIN, RoleName.PLATFORM_ADMIN):
            raise PermissionDeniedError("Only teachers or admins can review curricula.")
        cur = db.scalar(
            select(Curriculum).options(selectinload(Curriculum.versions)).where(Curriculum.id == curriculum_id)
        )
        if not cur:
            raise NotFoundError("Curriculum not found.")
        if not has_role(user, RoleName.PLATFORM_ADMIN, RoleName.INSTITUTION_ADMIN) and cur.owner_id != user.id:
            raise PermissionDeniedError("You do not own this curriculum.")

        latest = max(cur.versions, key=lambda v: v.version_number, default=None)
        if not latest:
            raise ConflictError("Curriculum has no versions to review.")

        if decision == ReviewDecision.APPROVED:
            latest.status = CurriculumStatus.APPROVED.value
            cur.status = CurriculumStatus.APPROVED.value
        elif decision == ReviewDecision.REJECTED:
            latest.status = CurriculumStatus.ARCHIVED.value
            cur.status = CurriculumStatus.ARCHIVED.value
        else:
            latest.status = CurriculumStatus.DRAFT.value
            cur.status = CurriculumStatus.DRAFT.value

        db.add(
            TeacherReview(
                reviewer_id=user.id,
                target_type="curriculum_version",
                target_id=latest.id,
                decision=decision.value,
                comment=comment,
            )
        )
        db.flush()
        db.refresh(cur)
        return cur

    @staticmethod
    def review_assignment(
        db: Session,
        user: User,
        *,
        assignment_id: uuid.UUID,
        decision: ReviewDecision,
        comment: str | None = None,
    ) -> Assignment:
        if not has_role(user, RoleName.TEACHER, RoleName.INSTITUTION_ADMIN, RoleName.PLATFORM_ADMIN):
            raise PermissionDeniedError("Only teachers or admins can review assignments.")
        asgn = db.get(Assignment, assignment_id)
        if not asgn:
            raise NotFoundError("Assignment not found.")
        if not has_role(user, RoleName.PLATFORM_ADMIN, RoleName.INSTITUTION_ADMIN) and asgn.created_by != user.id:
            raise PermissionDeniedError("You do not own this assignment.")

        if decision == ReviewDecision.APPROVED:
            from app.schemas.assignment import PublishRequest
            from app.services.assignments import AssignmentService
            asgn = AssignmentService(db).publish(asgn.id, PublishRequest(class_id=asgn.class_id), user)
        elif decision == ReviewDecision.REJECTED:
            asgn.status = AssignmentStatus.ARCHIVED.value
        else:
            asgn.status = AssignmentStatus.DRAFT.value

        db.add(
            TeacherReview(
                reviewer_id=user.id,
                target_type="assignment",
                target_id=asgn.id,
                decision=decision.value,
                comment=comment,
            )
        )
        db.flush()
        db.refresh(asgn)
        return asgn
