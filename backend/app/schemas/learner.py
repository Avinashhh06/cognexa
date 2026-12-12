import uuid

from pydantic import Field

from app.schemas.common import RequestModel, ResponseModel


class LearnerProfileResponse(ResponseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    grade_level: str | None
    bio: str | None
    timezone: str
    weekly_study_minutes: int


class LearnerProfileUpdate(RequestModel):
    grade_level: str | None = Field(default=None, max_length=50)
    bio: str | None = Field(default=None, max_length=2000)
    timezone: str | None = Field(default=None, max_length=64)
    weekly_study_minutes: int | None = Field(default=None, ge=0, le=10080)


class MasteryResponse(ResponseModel):
    topic_id: uuid.UUID
    mastery: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    attempts: int


class ProgressResponse(ResponseModel):
    submissions_total: int
    submissions_evaluated: int
    average_score_pct: float | None
    average_mastery: float | None
    topics_tracked: int
