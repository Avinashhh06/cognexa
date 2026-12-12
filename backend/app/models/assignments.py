"""Assignment tables: questions, options, answer keys, rubrics, publications."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, JsonType, TimestampMixin, UUIDMixin


class Assignment(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "assignments"
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    class_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("classes.id", ondelete="SET NULL"), index=True)
    curriculum_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("curricula.id", ondelete="SET NULL"), index=True)
    topic_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="intermediate", nullable=False)
    max_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    generated_by_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id", ondelete="SET NULL"))
    questions: Mapped[list["AssignmentQuestion"]] = relationship(
        back_populates="assignment", cascade="all, delete-orphan", order_by="AssignmentQuestion.position"
    )
    publications: Mapped[list["AssignmentPublication"]] = relationship(back_populates="assignment", cascade="all, delete-orphan")


class AssignmentQuestion(Base, UUIDMixin):
    __tablename__ = "assignment_questions"
    __table_args__ = (UniqueConstraint("assignment_id", "position", name="uq_assignment_questions_position"),)
    assignment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assignments.id", ondelete="CASCADE"), index=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    question_type: Mapped[str] = mapped_column(String(20), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    points: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    topic_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), index=True)
    explanation: Mapped[str | None] = mapped_column(Text)
    assignment: Mapped[Assignment] = relationship(back_populates="questions")
    options: Mapped[list["QuestionOption"]] = relationship(
        back_populates="question", cascade="all, delete-orphan", order_by="QuestionOption.position"
    )
    answer_key: Mapped["AnswerKey | None"] = relationship(back_populates="question", cascade="all, delete-orphan", uselist=False)
    rubric: Mapped["Rubric | None"] = relationship(back_populates="question", cascade="all, delete-orphan", uselist=False)


class QuestionOption(Base, UUIDMixin):
    """Option text only. Correctness lives in answer_keys so it is never leaked to students."""
    __tablename__ = "question_options"
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assignment_questions.id", ondelete="CASCADE"), index=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    question: Mapped[AssignmentQuestion] = relationship(back_populates="options")


class AnswerKey(Base, UUIDMixin):
    __tablename__ = "answer_keys"
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assignment_questions.id", ondelete="CASCADE"), unique=True, nullable=False)
    correct_option_ids: Mapped[list] = mapped_column(JsonType, default=list, nullable=False)
    reference_answer: Mapped[str | None] = mapped_column(Text)
    question: Mapped[AssignmentQuestion] = relationship(back_populates="answer_key")


class Rubric(Base, UUIDMixin):
    __tablename__ = "rubrics"
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assignment_questions.id", ondelete="CASCADE"), unique=True, nullable=False)
    criteria: Mapped[list] = mapped_column(JsonType, default=list, nullable=False)  # [{name, description, max_points}]
    question: Mapped[AssignmentQuestion] = relationship(back_populates="rubric")


class AssignmentPublication(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "assignment_publications"
    assignment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assignments.id", ondelete="CASCADE"), index=True, nullable=False)
    class_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    published_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    assignment: Mapped[Assignment] = relationship(back_populates="publications")
