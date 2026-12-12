"""Assessment: submissions, evaluations, mastery, recommendations, study plans."""
import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, JsonType, TimestampMixin, UUIDMixin


class Submission(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "submissions"
    __table_args__ = (UniqueConstraint("assignment_id", "student_id", "attempt_number", name="uq_submissions_attempt"),)
    assignment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assignments.id", ondelete="CASCADE"), index=True, nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="submitted", index=True, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    answers: Mapped[list["SubmissionAnswer"]] = relationship(back_populates="submission", cascade="all, delete-orphan")
    evaluation: Mapped["Evaluation | None"] = relationship(back_populates="submission", cascade="all, delete-orphan", uselist=False)


class SubmissionAnswer(Base, UUIDMixin):
    __tablename__ = "submission_answers"
    __table_args__ = (UniqueConstraint("submission_id", "question_id", name="uq_submission_answers_question"),)
    submission_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), index=True, nullable=False)
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assignment_questions.id", ondelete="CASCADE"), index=True, nullable=False)
    selected_option_ids: Mapped[list] = mapped_column(JsonType, default=list, nullable=False)
    answer_text: Mapped[str | None] = mapped_column(Text)
    submission: Mapped[Submission] = relationship(back_populates="answers")


class Evaluation(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "evaluations"
    submission_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), unique=True, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, nullable=False)
    evaluator: Mapped[str] = mapped_column(String(30), nullable=False)  # auto | agent | teacher
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id", ondelete="SET NULL"))
    summary: Mapped[str | None] = mapped_column(Text)
    submission: Mapped[Submission] = relationship(back_populates="evaluation")
    feedback: Mapped[list["EvaluationFeedback"]] = relationship(back_populates="evaluation", cascade="all, delete-orphan")


class EvaluationFeedback(Base, UUIDMixin):
    __tablename__ = "evaluation_feedback"
    evaluation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("evaluations.id", ondelete="CASCADE"), index=True, nullable=False)
    question_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assignment_questions.id", ondelete="SET NULL"))
    points_awarded: Mapped[float] = mapped_column(Float, nullable=False)
    is_correct: Mapped[bool | None] = mapped_column(Boolean)
    comment: Mapped[str | None] = mapped_column(Text)
    evaluation: Mapped[Evaluation] = relationship(back_populates="feedback")


class MasteryRecord(Base, UUIDMixin, TimestampMixin):
    """Current mastery per learner/topic. Written only via the mastery service (adaptive_learning)."""
    __tablename__ = "mastery_records"
    __table_args__ = (UniqueConstraint("learner_id", "topic_id", name="uq_mastery_learner_topic"),)
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    topic_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), index=True, nullable=False)
    mastery: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # 0..1
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LearningRecommendation(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "learning_recommendations"
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    topic_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(40), nullable=False)  # review | practice | advance
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_dismissed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class StudyPlan(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "study_plans"
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    curriculum_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("curricula.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    generated_by_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id", ondelete="SET NULL"))
    items: Mapped[list["StudyPlanItem"]] = relationship(back_populates="plan", cascade="all, delete-orphan", order_by="StudyPlanItem.position")


class StudyPlanItem(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "study_plan_items"
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("study_plans.id", ondelete="CASCADE"), index=True, nullable=False)
    topic_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"))
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    scheduled_for: Mapped[date | None] = mapped_column(Date)
    estimated_minutes: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    plan: Mapped[StudyPlan] = relationship(back_populates="items")
