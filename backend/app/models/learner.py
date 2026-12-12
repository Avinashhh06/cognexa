"""Learner profile tables."""
import uuid
from datetime import date

from sqlalchemy import Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, JsonType, TimestampMixin, UUIDMixin


class LearnerProfile(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "learner_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    grade_level: Mapped[str | None] = mapped_column(String(50))
    bio: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    weekly_study_minutes: Mapped[int] = mapped_column(Integer, default=300, nullable=False)


class LearnerGoal(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "learner_goals"
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learner_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("subjects.id", ondelete="SET NULL"))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date)


class LearnerSkill(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "learner_skills"
    __table_args__ = (UniqueConstraint("learner_id", "name", name="uq_learner_skills_learner_name"),)
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learner_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    self_rated_level: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # 0..1


class LearnerPreference(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "learner_preferences"
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learner_profiles.id", ondelete="CASCADE"), unique=True, nullable=False)
    preferred_difficulty: Mapped[str] = mapped_column(String(20), default="intermediate", nullable=False)
    learning_style: Mapped[str | None] = mapped_column(String(50))
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    extra: Mapped[dict] = mapped_column(JsonType, default=dict, nullable=False)  # genuinely flexible


class EngagementSnapshot(Base, UUIDMixin, TimestampMixin):
    """Observed LMS engagement counters normalized to xAPI-Edu-Data definitions (0-100)."""
    __tablename__ = "engagement_snapshots"
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    raised_hands: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    visited_resources: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    announcements_viewed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    discussion_participation: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    absence_band: Mapped[str] = mapped_column(String(20), default="Under-7", nullable=False)
    course: Mapped[str] = mapped_column(String(80), default="IT", nullable=False)
    stage: Mapped[str] = mapped_column(String(40), default="MiddleSchool", nullable=False)
    semester: Mapped[str] = mapped_column(String(10), default="F", nullable=False)
    origin: Mapped[str] = mapped_column(String(30), default="observed_cognexa", nullable=False)
