import logging
import uuid

from fastapi import APIRouter, Depends, status

from app.agents.adapters import RagServiceClientAdapter
from app.agents.module_summary import ModuleSummaryInput
from app.agents.workflows.module_summary_workflow import run_module_summary
from app.core.errors import NotFoundError, PermissionDeniedError
from app.models import Membership, Subject
from app.models.enums import RoleName
from app.schemas.curriculum import (ChapterResponse, CurriculumCreate, CurriculumResponse, CurriculumUpdate,
                                    ModuleSummarizeRequest, ModuleSummaryResponse,
                                    SubjectCreate, SubjectResponse, TopicResponse)
from app.security.deps import CurrentUser, DbSession, has_role, require_roles
from app.services.ai_ops import AgentRunService
from app.services.audit import audit
from app.services.curriculum import CurriculumService
from app.services.documents import get_rag_service, resolve_tenant_id
from app.services.inference import get_gateway

log = logging.getLogger("cognexa.api.curricula")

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


@router.post("/{curriculum_id}/chapters/{chapter_id}/summarize", response_model=ModuleSummaryResponse)
async def summarize_curriculum_chapter(
    curriculum_id: uuid.UUID,
    chapter_id: uuid.UUID,
    body: ModuleSummarizeRequest,
    db: DbSession,
    user=Author,
):
    svc = CurriculumService(db)
    cur = svc.get(curriculum_id, user)
    if cur.owner_id != user.id and not has_role(user, RoleName.INSTITUTION_ADMIN, RoleName.PLATFORM_ADMIN):
        raise PermissionDeniedError("Not authorized to summarize modules in this curriculum")
    chapters = svc.current_chapters(cur)
    chapter = next((c for c in chapters if c.id == chapter_id), None)
    if chapter is None:
        raise NotFoundError("Chapter not found")

    if chapter.summary and chapter.summary.strip() and not body.force:
        return ModuleSummaryResponse(
            module_id=str(chapter.id),
            summary=chapter.summary,
            status="success",
            source="module_only",
            citations=[],
        )

    topic_lines: list[str] = []
    topic_titles: list[str] = []
    for t in chapter.topics:
        topic_titles.append(t.title)
        parts = [t.title]
        if t.description and t.description.strip():
            parts.append(t.description.strip())
        if t.outcomes:
            parts.append("Outcomes: " + "; ".join(o.description for o in t.outcomes))
        topic_lines.append(" — ".join(parts))

    subj = db.get(Subject, cur.subject_id)
    req_input = ModuleSummaryInput(
        module_id=str(chapter.id),
        module_title=chapter.title,
        module_content="\n".join(topic_lines),
        topics=topic_titles,
        subject_name=subj.name if subj else None,
        document_ids=[str(d) for d in body.document_ids] if body.document_ids else None,
    )

    run = AgentRunService.create_run(
        db,
        agent_name="module_summary",
        requested_by=user.id,
        input_payload={"curriculum_id": str(cur.id), "chapter_id": str(chapter.id), "force": body.force},
    )
    try:
        from sqlalchemy import select
        inst_id = cur.institution_id or db.scalar(select(Membership.institution_id).where(Membership.user_id == user.id))
        tenant_id = resolve_tenant_id(inst_id, user.id)
        try:
            rag_client: RagServiceClientAdapter | None = RagServiceClientAdapter(get_rag_service(), tenant_id=tenant_id)
        except Exception as rag_exc:
            log.warning("module_summary_rag_init_skipped chapter_id=%s err=%s", chapter.id, type(rag_exc).__name__)
            rag_client = None

        state = await run_module_summary(req_input, gateway=get_gateway(), rag_client=rag_client)
        result = state["result"]
        usage = state.get("usage") or {}

        if result.status == "success" and result.summary:
            chapter.summary = result.summary
            db.flush()
            AgentRunService.complete_run(
                db,
                run,
                output_payload={"module_id": result.module_id, "status": result.status, "source": result.source},
                model=usage.get("model"),
                prompt_tokens=int(usage.get("prompt_tokens", 0)),
                completion_tokens=int(usage.get("completion_tokens", 0)),
            )
            audit(db, "curriculum.chapter_summarized", user.id, "chapter", chapter.id)
        elif result.status == "insufficient_context":
            AgentRunService.complete_run(
                db,
                run,
                output_payload={"module_id": result.module_id, "status": result.status, "reason": result.reason},
                model=usage.get("model"),
                prompt_tokens=int(usage.get("prompt_tokens", 0)),
                completion_tokens=int(usage.get("completion_tokens", 0)),
            )
        else:
            AgentRunService.fail_run(db, run, error=result.reason or "Module summary generation failed.")

        return ModuleSummaryResponse.model_validate(result.model_dump())
    except Exception as exc:
        log.exception("module_summary_endpoint_error chapter_id=%s", chapter.id)
        AgentRunService.fail_run(db, run, error=f"{type(exc).__name__}: {exc}")
        return ModuleSummaryResponse(
            module_id=str(chapter.id),
            summary=None,
            status="failed",
            source="none",
            citations=[],
            reason="Unable to generate module summary right now.",
        )
