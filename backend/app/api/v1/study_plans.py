"""Study plan endpoints."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from fastapi import APIRouter, status
from pydantic import Field

from app.models.enums import StudyItemStatus
from app.schemas.common import RequestModel, ResponseModel
from app.security.deps import CurrentUser, DbSession
from app.services.study_plans import StudyPlanService

router = APIRouter(prefix="/study-plans", tags=["study-plans"])


class StudyPlanGenerateRequest(RequestModel):
    available_hours_per_week: float = Field(default=5.0, ge=1.0, le=60.0)
    preferred_days: list[str] = Field(default_factory=lambda: ["Mon", "Wed", "Fri"])
    curriculum_id: uuid.UUID | None = None


class StudyPlanItemStatusRequest(RequestModel):
    status: StudyItemStatus


class StudyPlanItemResponse(ResponseModel):
    id: uuid.UUID
    topic_id: uuid.UUID | None
    position: int
    title: str
    scheduled_for: date | None
    estimated_minutes: int | None
    status: str


class StudyPlanResponse(ResponseModel):
    id: uuid.UUID
    learner_id: uuid.UUID
    curriculum_id: uuid.UUID | None
    is_active: bool
    created_at: datetime
    items: list[StudyPlanItemResponse] = []


@router.post("/generate", response_model=StudyPlanResponse, status_code=status.HTTP_201_CREATED)
def generate_study_plan(body: StudyPlanGenerateRequest, user: CurrentUser, db: DbSession):
    return StudyPlanService.generate_plan_for_student(
        db,
        user,
        available_hours_per_week=body.available_hours_per_week,
        preferred_days=body.preferred_days,
        curriculum_id=body.curriculum_id,
    )


@router.get("/active", response_model=StudyPlanResponse | None)
def get_active_study_plan(user: CurrentUser, db: DbSession):
    return StudyPlanService.get_active_plan(db, user)


@router.patch("/items/{item_id}", response_model=StudyPlanItemResponse)
def update_study_plan_item(item_id: uuid.UUID, body: StudyPlanItemStatusRequest, user: CurrentUser, db: DbSession):
    return StudyPlanService.update_item_status(db, user, item_id, body.status)
