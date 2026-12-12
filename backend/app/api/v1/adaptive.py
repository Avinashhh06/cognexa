"""Adaptive learning report and observed engagement snapshot endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, status
from pydantic import Field

from app.adaptive_learning.schemas import AdaptiveReport
from app.agents.adapters import (
    SqlAccessPolicy,
    SqlAssessmentEvidenceRepository,
    SqlLearnerSnapshotRepository,
)
from app.agents.workflows.adaptive_learning_workflow import AdaptiveDeps, run_adaptive_learning
from app.core.errors import AppError, NotFoundError, PermissionDeniedError
from app.models import EngagementSnapshot
from app.schemas.common import RequestModel, ResponseModel
from app.security.deps import CurrentUser, DbSession
from app.services.inference import get_gateway
from app.services.inference.adapters import AgentLLMGatewayAdapter

router = APIRouter(tags=["adaptive-learning"])


class EngagementSnapshotCreate(RequestModel):
    raised_hands: int = Field(default=0, ge=0, le=100)
    visited_resources: int = Field(default=0, ge=0, le=100)
    announcements_viewed: int = Field(default=0, ge=0, le=100)
    discussion_participation: int = Field(default=0, ge=0, le=100)
    absence_band: str = Field(default="Under-7", pattern="^(Under-7|Above-7)$")
    course: str = Field(default="IT", min_length=1, max_length=80)
    stage: str = Field(default="MiddleSchool", min_length=1, max_length=40)
    semester: str = Field(default="F", pattern="^(F|S)$")


class EngagementSnapshotResponse(ResponseModel):
    id: uuid.UUID
    learner_id: uuid.UUID
    raised_hands: int
    visited_resources: int
    announcements_viewed: int
    discussion_participation: int
    absence_band: str
    course: str
    stage: str
    semester: str
    origin: str


@router.post("/learners/me/engagement", response_model=EngagementSnapshotResponse, status_code=status.HTTP_201_CREATED)
def record_engagement_snapshot(body: EngagementSnapshotCreate, user: CurrentUser, db: DbSession):
    snap = EngagementSnapshot(
        learner_id=user.id,
        raised_hands=body.raised_hands,
        visited_resources=body.visited_resources,
        announcements_viewed=body.announcements_viewed,
        discussion_participation=body.discussion_participation,
        absence_band=body.absence_band,
        course=body.course,
        stage=body.stage,
        semester=body.semester,
        origin="observed_cognexa",
    )
    db.add(snap)
    db.flush()
    db.refresh(snap)
    return snap


@router.get("/learners/{learner_id}/adaptive-report", response_model=AdaptiveReport)
async def get_adaptive_report(
    learner_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    topic_id: str | None = None,
    include_llm: bool = False,
):
    gateway = AgentLLMGatewayAdapter(get_gateway()) if include_llm else None
    deps = AdaptiveDeps(
        access=SqlAccessPolicy(db),
        snapshots=SqlLearnerSnapshotRepository(db),
        evidence=SqlAssessmentEvidenceRepository(db),
        llm=gateway,
    )
    state = await run_adaptive_learning(
        deps,
        requester_id=str(user.id),
        learner_id=str(learner_id),
        topic_id=topic_id,
        use_llm=include_llm,
    )
    st = state.get("status")
    if st == "forbidden":
        raise PermissionDeniedError("Not authorized to view this learner's adaptive report.")
    if st == "not_found":
        raise NotFoundError("No engagement snapshot found for this learner.")
    if st == "invalid_report" or not state.get("report"):
        raise AppError("Failed to compute a valid adaptive report.")
    return state["report"]
