"""Subjects and curricula (versioned). Explicit transaction boundary is the request session."""
import uuid

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.models import Chapter, Curriculum, CurriculumVersion, LearningOutcome, Subject, Topic, User
from app.models.enums import CurriculumStatus, RoleName
from app.schemas.curriculum import CurriculumCreate, CurriculumUpdate, SubjectCreate
from app.security.deps import has_role
from app.services.audit import audit


class CurriculumService:
    def __init__(self, db: Session):
        self.db = db

    def create_subject(self, data: SubjectCreate, actor: User) -> Subject:
        subj = Subject(**data.model_dump())
        self.db.add(subj)
        try:
            self.db.flush()
        except IntegrityError as exc:
            raise ConflictError("Subject name or code already exists") from exc
        audit(self.db, "subject.create", actor.id, "subject", subj.id)
        return subj

    def list_subjects(self) -> list[Subject]:
        return list(self.db.scalars(select(Subject).order_by(Subject.name)))

    def create_curriculum(self, data: CurriculumCreate, actor: User) -> Curriculum:
        if self.db.get(Subject, data.subject_id) is None:
            raise NotFoundError("Subject not found")
        cur = Curriculum(subject_id=data.subject_id, owner_id=actor.id, title=data.title,
                         description=data.description, class_id=data.class_id, status=CurriculumStatus.DRAFT.value)
        self.db.add(cur)
        self.db.flush()
        ver = self.add_version(cur, data, actor.id)
        cur.current_version_id = ver.id
        audit(self.db, "curriculum.create", actor.id, "curriculum", cur.id)
        self.db.flush()
        return self.get(cur.id, actor)

    def add_version(
        self,
        cur: Curriculum,
        data: CurriculumCreate,
        user_id: uuid.UUID,
        run_id: uuid.UUID | None = None,
        change_note: str | None = None,
    ) -> CurriculumVersion:
        n = (max((v.version_number for v in cur.versions), default=0)) + 1
        ver = CurriculumVersion(
            curriculum_id=cur.id,
            version_number=n,
            created_by=user_id,
            generated_by_run_id=run_id,
            change_note=change_note,
        )
        self.db.add(ver)
        self.db.flush()
        for ci, ch in enumerate(data.chapters, 1):
            chapter = Chapter(version_id=ver.id, title=ch.title, summary=ch.summary, position=ci)
            self.db.add(chapter)
            self.db.flush()
            for ti, tp in enumerate(ch.topics, 1):
                topic = Topic(chapter_id=chapter.id, title=tp.title, description=tp.description, position=ti,
                              estimated_minutes=tp.estimated_minutes, difficulty=tp.difficulty.value)
                self.db.add(topic)
                self.db.flush()
                for o in tp.outcomes:
                    self.db.add(LearningOutcome(topic_id=topic.id, description=o))
        self.db.flush()
        self.db.expire(cur, ["versions"])  # collection was loaded before this row existed
        return ver

    def _visible(self, cur: Curriculum, actor: User) -> bool:
        if has_role(actor, RoleName.PLATFORM_ADMIN) or cur.owner_id == actor.id:
            return True
        return cur.status == CurriculumStatus.APPROVED.value

    def get(self, curriculum_id: uuid.UUID, actor: User) -> Curriculum:
        cur = self.db.scalar(select(Curriculum).where(Curriculum.id == curriculum_id).options(selectinload(Curriculum.versions)))
        if cur is None or not self._visible(cur, actor):
            raise NotFoundError("Curriculum not found")  # 404 not 403: do not leak existence
        return cur

    def list_visible(self, actor: User) -> list[Curriculum]:
        q = select(Curriculum).order_by(Curriculum.created_at.desc())
        if not has_role(actor, RoleName.PLATFORM_ADMIN):
            q = q.where(or_(Curriculum.owner_id == actor.id, Curriculum.status == CurriculumStatus.APPROVED.value))
        return list(self.db.scalars(q))

    def current_chapters(self, cur: Curriculum) -> list[Chapter]:
        if cur.current_version_id is None:
            return []
        return list(self.db.scalars(
            select(Chapter).where(Chapter.version_id == cur.current_version_id)
            .options(selectinload(Chapter.topics).selectinload(Topic.outcomes)).order_by(Chapter.position)))

    def topics(self, cur: Curriculum) -> list[Topic]:
        return [t for ch in self.current_chapters(cur) for t in ch.topics]

    def update_curriculum(self, curriculum_id: uuid.UUID, data: CurriculumUpdate, actor: User) -> Curriculum:
        cur = self.get(curriculum_id, actor)
        self.require_owner(cur, actor)
        cur.title = data.title
        cur.description = data.description
        payload = CurriculumCreate(
            subject_id=cur.subject_id,
            title=data.title,
            description=data.description,
            class_id=cur.class_id,
            chapters=data.chapters,
        )
        ver = self.add_version(cur, payload, actor.id, change_note=data.change_note)
        cur.current_version_id = ver.id
        audit(
            self.db,
            "curriculum.update",
            actor.id,
            "curriculum",
            cur.id,
            details={"version_number": ver.version_number},
        )
        self.db.flush()
        return self.get(cur.id, actor)

    def require_owner(self, cur: Curriculum, actor: User) -> None:
        if cur.owner_id != actor.id and not has_role(actor, RoleName.PLATFORM_ADMIN):
            raise PermissionDeniedError("Only the curriculum owner can modify it")
