import uuid

from fastapi import APIRouter, Depends, status

from app.models.enums import RoleName
from app.schemas.curriculum import (ChapterResponse, CurriculumCreate, CurriculumResponse, CurriculumUpdate,
                                    SubjectCreate, SubjectResponse, TopicResponse)
from app.security.deps import CurrentUser, DbSession, require_roles
from app.services.curriculum import CurriculumService

subjects_router = APIRouter(prefix="/subjects", tags=["subjects"])
router = APIRouter(prefix="/curricula", tags=["curricula"])
Author = Depends(require_roles(RoleName.TEACHER, RoleName.INSTITUTION_ADMIN))


def _topic(t) -> TopicResponse:
    return TopicResponse(id=t.id, chapter_id=t.chapter_id, title=t.title, description=t.description, position=t.position,
                         estimated_minutes=t.estimated_minutes, difficulty=t.difficulty, outcomes=[o.description for o in t.outcomes])


def _full(svc: CurriculumService, cur) -> CurriculumResponse:
    chapters = [ChapterResponse(id=c.id, title=c.title, summary=c.summary, position=c.position, topics=[_topic(t) for t in c.topics])
                for c in svc.current_chapters(cur)]
    vn = next((v.version_number for v in cur.versions if v.id == cur.current_version_id), None)
    return CurriculumResponse(id=cur.id, subject_id=cur.subject_id, owner_id=cur.owner_id, title=cur.title, description=cur.description,
                              status=cur.status, current_version_id=cur.current_version_id, version_number=vn, chapters=chapters,
                              created_at=cur.created_at)


@subjects_router.get("", response_model=list[SubjectResponse])
def list_subjects(_: CurrentUser, db: DbSession):
    return CurriculumService(db).list_subjects()


@subjects_router.post("", response_model=SubjectResponse, status_code=status.HTTP_201_CREATED)
def create_subject(body: SubjectCreate, db: DbSession, user=Author):
    return CurriculumService(db).create_subject(body, user)


@router.get("", response_model=list[CurriculumResponse])
def list_curricula(user: CurrentUser, db: DbSession):
    svc = CurriculumService(db)
    return [_full(svc, c) for c in svc.list_visible(user)]


@router.post("", response_model=CurriculumResponse, status_code=status.HTTP_201_CREATED)
def create_curriculum(body: CurriculumCreate, db: DbSession, user=Author):
    svc = CurriculumService(db)
    return _full(svc, svc.create_curriculum(body, user))


@router.get("/{curriculum_id}", response_model=CurriculumResponse)
def get_curriculum(curriculum_id: uuid.UUID, user: CurrentUser, db: DbSession):
    svc = CurriculumService(db)
    return _full(svc, svc.get(curriculum_id, user))


@router.put("/{curriculum_id}", response_model=CurriculumResponse)
def update_curriculum(curriculum_id: uuid.UUID, body: CurriculumUpdate, db: DbSession, user=Author):
    svc = CurriculumService(db)
    return _full(svc, svc.update_curriculum(curriculum_id, body, user))


@router.get("/{curriculum_id}/topics", response_model=list[TopicResponse])
def curriculum_topics(curriculum_id: uuid.UUID, user: CurrentUser, db: DbSession):
    svc = CurriculumService(db)
    return [_topic(t) for t in svc.topics(svc.get(curriculum_id, user))]
