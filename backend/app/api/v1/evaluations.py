"""Evaluation and learner results endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter

from app.schemas.common import ResponseModel
from app.security.deps import CurrentUser, DbSession
from app.services.evaluations import EvaluationService

router = APIRouter(tags=["evaluations"])


class EvaluationFeedbackResponse(ResponseModel):
    id: uuid.UUID
    question_id: uuid.UUID | None
    points_awarded: float
    is_correct: bool | None
    comment: str | None


class EvaluationResponse(ResponseModel):
    id: uuid.UUID
    submission_id: uuid.UUID
    assignment_id: uuid.UUID | None = None
    assignment_title: str | None = None
    submitted_at: datetime | None = None
    submission_status: str | None = None
    score: float
    max_score: float
    evaluator: str
    agent_run_id: uuid.UUID | None
    summary: str | None
    created_at: datetime
    feedback: list[EvaluationFeedbackResponse] = []


@router.post("/submissions/{submission_id}/evaluate", response_model=EvaluationResponse)
def evaluate_submission(submission_id: uuid.UUID, user: CurrentUser, db: DbSession):
    return EvaluationService.evaluate_submission(db, user, submission_id)


@router.get("/learners/me/results", response_model=list[EvaluationResponse])
def my_results(user: CurrentUser, db: DbSession):
    return EvaluationService.list_my_results(db, user)
