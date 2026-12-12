"""Academic structure: subjects, curricula (versioned), chapters, topics."""
import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, JsonType, TimestampMixin, UUIDMixin


class Subject(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "subjects"
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    code: Mapped[str | None] = mapped_column(String(30), unique=True)
    description: Mapped[str | None] = mapped_column(Text)


class Curriculum(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "curricula"
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"), index=True, nullable=False)
    institution_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("institutions.id", ondelete="SET NULL"), index=True)
    class_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("classes.id", ondelete="SET NULL"), index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True, nullable=False)
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("curriculum_versions.id", ondelete="SET NULL", use_alter=True, name="fk_curricula_current_version")
    )
    versions: Mapped[list["CurriculumVersion"]] = relationship(
        back_populates="curriculum", foreign_keys="CurriculumVersion.curriculum_id", cascade="all, delete-orphan"
    )


class CurriculumVersion(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "curriculum_versions"
    __table_args__ = (UniqueConstraint("curriculum_id", "version_number", name="uq_curriculum_versions_number"),)
    curriculum_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("curricula.id", ondelete="CASCADE"), index=True, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    generated_by_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id", ondelete="SET NULL"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    change_note: Mapped[str | None] = mapped_column(Text)
    curriculum: Mapped[Curriculum] = relationship(back_populates="versions", foreign_keys=[curriculum_id])
    chapters: Mapped[list["Chapter"]] = relationship(back_populates="version", cascade="all, delete-orphan", order_by="Chapter.position")


class Chapter(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "chapters"
    __table_args__ = (UniqueConstraint("version_id", "position", name="uq_chapters_version_position"),)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("curriculum_versions.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[CurriculumVersion] = relationship(back_populates="chapters")
    topics: Mapped[list["Topic"]] = relationship(back_populates="chapter", cascade="all, delete-orphan", order_by="Topic.position")


class Topic(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("chapter_id", "position", name="uq_topics_chapter_position"),)
    chapter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_minutes: Mapped[int | None] = mapped_column(Integer)
    difficulty: Mapped[str] = mapped_column(String(20), default="intermediate", nullable=False)
    source_chunk_ids: Mapped[list] = mapped_column(JsonType, default=list, nullable=False)  # grounding refs
    chapter: Mapped[Chapter] = relationship(back_populates="topics")
    outcomes: Mapped[list["LearningOutcome"]] = relationship(back_populates="topic", cascade="all, delete-orphan")


class LearningOutcome(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "learning_outcomes"
    topic_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    bloom_level: Mapped[str | None] = mapped_column(String(30))
    topic: Mapped[Topic] = relationship(back_populates="outcomes")


class Prerequisite(Base):
    __tablename__ = "prerequisites"
    topic_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True)
    prerequisite_topic_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True, index=True)
    is_hard: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
