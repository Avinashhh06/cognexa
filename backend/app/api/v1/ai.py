"""AI Agentic workflows, AI Tutor, Teacher Review, and Agent Run monitoring endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.agents.adapters import RagServiceClientAdapter
from app.agents.assignment_generator import AssignmentGenerationRequest
from app.agents.curriculum_planner import CurriculumGenerationRequest
from app.agents.workflows.ai_tutoring_workflow import run_ai_tutoring
from app.agents.workflows.assignment_generation_workflow import run_assignment_generation
from app.agents.workflows.curriculum_generation_workflow import run_curriculum_generation
from app.agents.workflows.learner_onboarding_workflow import run_learner_onboarding
from app.core.errors import AppError, NotFoundError
from app.models import (
    EngagementSnapshot,
    LearnerProfile,
    Membership,
    ReviewDecision,
    RoleName,
    TutorMessage,
    TutorSession,
)
from app.schemas.assignment import AssignmentResponse
from app.schemas.common import RequestModel, ResponseModel
from app.schemas.curriculum import CurriculumResponse
from app.security.deps import CurrentUser, DbSession, require_roles
from app.api.v1.curricula import _full as _full_curriculum
from app.services.ai_ops import AgentRunService, TeacherReviewService
from app.services.assignments import AssignmentService, to_response as _assignment_to_response
from app.services.curriculum import CurriculumService
from app.services.documents import get_rag_service, resolve_tenant_id
from app.services.inference import get_gateway
from app.services.study_plans import StudyPlanService

router = APIRouter(tags=["ai"])


class ReviewRequest(RequestModel):
    decision: ReviewDecision
    comment: str | None = Field(default=None, max_length=1000)


class AgentEventResponse(ResponseModel):
    id: uuid.UUID
    sequence: int
    event_type: str
    data: dict[str, Any]
    created_at: datetime


class AgentRunResponse(ResponseModel):
    id: uuid.UUID
    agent_name: str
    requested_by: uuid.UUID | None
    status: str
    input_payload: dict[str, Any]
    output_payload: dict[str, Any] | None
    model: str | None
    prompt_tokens: int
    completion_tokens: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    events: list[AgentEventResponse] = []


class OnboardingRequest(RequestModel):
    grade_level: str = Field(default="MiddleSchool", max_length=50)
    preferred_difficulty: str = Field(default="intermediate", max_length=20)
    weekly_study_minutes: int = Field(default=300, ge=60, le=3600)
    subject_interests: list[str] = Field(default_factory=lambda: ["Core Foundations"], max_length=10)


class TutorSessionCreate(RequestModel):
    title: str | None = Field(default="Study Session", max_length=250)
    topic_id: uuid.UUID | None = None


class TutorMessageRequest(RequestModel):
    question: str = Field(min_length=1, max_length=2000)
    subject: str | None = None
    topic: str | None = None
    document_ids: list[uuid.UUID] | None = None


class TutorMessageResponse(ResponseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    role: str
    content: str
    citations: list[dict[str, Any]]
    agent_run_id: uuid.UUID | None
    created_at: datetime


class TutorSessionResponse(ResponseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    topic_id: uuid.UUID | None
    title: str | None
    created_at: datetime
    messages: list[TutorMessageResponse] = []


def _tenant_for_user(db: DbSession, user: CurrentUser) -> str:
    inst_id = db.scalar(select(Membership.institution_id).where(Membership.user_id == user.id))
    return resolve_tenant_id(inst_id, user.id if inst_id is None else None)


@router.post("/ai/onboarding")
async def run_onboarding(body: OnboardingRequest, user: CurrentUser, db: DbSession):
    run = AgentRunService.create_run(
        db,
        agent_name="learner_onboarding",
        requested_by=user.id,
        input_payload=body.model_dump(),
    )
    prof = db.scalar(select(LearnerProfile).where(LearnerProfile.user_id == user.id))
    if not prof:
        prof = LearnerProfile(
            user_id=user.id,
            grade_level=body.grade_level,
            weekly_study_minutes=body.weekly_study_minutes,
        )
        db.add(prof)
    else:
        prof.grade_level = body.grade_level
        prof.weekly_study_minutes = body.weekly_study_minutes

    if not db.scalar(select(EngagementSnapshot).where(EngagementSnapshot.learner_id == user.id)):
        db.add(
            EngagementSnapshot(
                learner_id=user.id,
                raised_hands=0,
                visited_resources=0,
                announcements_viewed=0,
                discussion_participation=0,
                absence_band="Under-7",
                course=body.subject_interests[0] if body.subject_interests else "General",
                stage=body.grade_level,
                semester="F",
                origin="observed_cognexa",
            )
        )
    db.flush()

    state = await run_learner_onboarding(
        learner_id=str(user.id),
        grade_level=body.grade_level,
        preferred_difficulty=body.preferred_difficulty,
        weekly_study_minutes=body.weekly_study_minutes,
        subject_interests=body.subject_interests,
    )
    AgentRunService.complete_run(
        db,
        run,
        output_payload={"status": state.get("status", "ok"), "plan_items": len(state["study_plan"].sessions)},
        model="deterministic",
    )
    return {
        "run_id": run.id,
        "status": state.get("status", "ok"),
        "report": state["report"],
        "study_plan": state["study_plan"],
    }


@router.post(
    "/ai/curricula/generate",
    response_model=CurriculumResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(RoleName.TEACHER, RoleName.INSTITUTION_ADMIN, RoleName.PLATFORM_ADMIN))],
)
async def ai_generate_curriculum(body: CurriculumGenerationRequest, user: CurrentUser, db: DbSession):
    run = AgentRunService.create_run(
        db,
        agent_name="curriculum_planner",
        requested_by=user.id,
        input_payload=body.model_dump(mode="json"),
    )
    try:
        rag_client = RagServiceClientAdapter(get_rag_service(), tenant_id=_tenant_for_user(db, user))
        state = await run_curriculum_generation(body, gateway=get_gateway(), rag_client=rag_client)
        if state.get("status") != "draft_ready":
            raise AppError("Generated curriculum failed validation.", details=state.get("validation_errors"))
        cur_svc = CurriculumService(db)
        cur = cur_svc.create_curriculum(state["curriculum"], user)
        usage = state.get("usage") or {}
        AgentRunService.complete_run(
            db,
            run,
            output_payload={"curriculum_id": str(cur.id), "citations": state.get("citations", [])},
            model=usage.get("model"),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )
        return _full_curriculum(cur_svc, cur)
    except Exception as exc:
        AgentRunService.fail_run(db, run, error=str(exc))
        raise


@router.post(
    "/ai/assignments/generate",
    response_model=AssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(RoleName.TEACHER, RoleName.INSTITUTION_ADMIN, RoleName.PLATFORM_ADMIN))],
)
async def ai_generate_assignment(body: AssignmentGenerationRequest, user: CurrentUser, db: DbSession):
    run = AgentRunService.create_run(
        db,
        agent_name="assignment_generator",
        requested_by=user.id,
        input_payload=body.model_dump(mode="json"),
    )
    try:
        rag_client = RagServiceClientAdapter(get_rag_service(), tenant_id=_tenant_for_user(db, user))
        state = await run_assignment_generation(body, gateway=get_gateway(), rag_client=rag_client)
        if state.get("status") != "draft_ready":
            raise AppError("Generated assignment failed validation.", details=state.get("validation_errors"))
        asgn = AssignmentService(db).create(state["assignment"], user, run_id=run.id)
        usage = state.get("usage") or {}
        AgentRunService.complete_run(
            db,
            run,
            output_payload={"assignment_id": str(asgn.id), "citations": state.get("citations", [])},
            model=usage.get("model"),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )
        return _assignment_to_response(asgn, True)
    except Exception as exc:
        AgentRunService.fail_run(db, run, error=str(exc))
        raise


@router.post("/curricula/{curriculum_id}/review", response_model=CurriculumResponse)
def review_curriculum(curriculum_id: uuid.UUID, body: ReviewRequest, user: CurrentUser, db: DbSession):
    cur = TeacherReviewService.review_curriculum(
        db,
        user,
        curriculum_id=curriculum_id,
        decision=body.decision,
        comment=body.comment,
    )
    return _full_curriculum(CurriculumService(db), cur)


@router.post("/assignments/{assignment_id}/review", response_model=AssignmentResponse)
def review_assignment(assignment_id: uuid.UUID, body: ReviewRequest, user: CurrentUser, db: DbSession):
    asgn = TeacherReviewService.review_assignment(
        db,
        user,
        assignment_id=assignment_id,
        decision=body.decision,
        comment=body.comment,
    )
    return _assignment_to_response(AssignmentService(db).load(asgn.id), True)


@router.post("/ai/tutor/sessions", response_model=TutorSessionResponse, status_code=status.HTTP_201_CREATED)
def create_tutor_session(body: TutorSessionCreate, user: CurrentUser, db: DbSession):
    sess = TutorSession(student_id=user.id, topic_id=body.topic_id, title=body.title)
    db.add(sess)
    db.flush()
    db.refresh(sess)
    return sess


@router.get("/ai/tutor/sessions", response_model=list[TutorSessionResponse])
def list_tutor_sessions(user: CurrentUser, db: DbSession):
    return list(
        db.scalars(
            select(TutorSession)
            .options(selectinload(TutorSession.messages))
            .where(TutorSession.student_id == user.id)
            .order_by(TutorSession.created_at.desc())
        ).all()
    )


@router.post("/ai/tutor/sessions/{session_id}/messages", response_model=TutorMessageResponse)
async def send_tutor_message(session_id: uuid.UUID, body: TutorMessageRequest, user: CurrentUser, db: DbSession):
    sess = db.get(TutorSession, session_id)
    if not sess or sess.student_id != user.id:
        raise NotFoundError("Tutor session not found.")

    now = datetime.now(timezone.utc)
    db.add(
        TutorMessage(
            session_id=sess.id,
            role="user",
            content=body.question,
            citations=[],
            created_at=now,
        )
    )
    db.flush()

    run = AgentRunService.create_run(
        db,
        agent_name="ai_tutor",
        requested_by=user.id,
        input_payload=body.model_dump(mode="json"),
    )
    doc_ids = [str(d) for d in body.document_ids] if body.document_ids else None
    try:
        rag_client = RagServiceClientAdapter(get_rag_service(), tenant_id=_tenant_for_user(db, user))
        state = await run_ai_tutoring(
            question=body.question,
            gateway=get_gateway(),
            rag_client=rag_client,
            subject=body.subject,
            topic=body.topic,
            document_ids=doc_ids,
        )
        reply = state["reply"]
        usage = state.get("usage") or {}
        AgentRunService.complete_run(
            db,
            run,
            output_payload={"sufficient_evidence": reply.sufficient_evidence, "citation_count": len(reply.citations)},
            model=usage.get("model"),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )
        assistant_msg = TutorMessage(
            session_id=sess.id,
            role="assistant",
            content=reply.answer,
            citations=[c.model_dump() for c in reply.citations],
            agent_run_id=run.id,
            created_at=datetime.now(timezone.utc),
        )
        db.add(assistant_msg)
        db.flush()
        db.refresh(assistant_msg)
        return assistant_msg
    except Exception as exc:
        AgentRunService.fail_run(db, run, error=str(exc))
        raise


@router.get("/ai/runs", response_model=list[AgentRunResponse])
def list_agent_runs(user: CurrentUser, db: DbSession, limit: int = 50):
    return AgentRunService.list_runs(db, user, limit=limit)


@router.get("/ai/runs/{run_id}", response_model=AgentRunResponse)
def get_agent_run(run_id: uuid.UUID, user: CurrentUser, db: DbSession):
    return AgentRunService.get_run(db, user, run_id)
