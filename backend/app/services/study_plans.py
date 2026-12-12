"""Study plan persistence and adaptive weekly schedule generation."""
from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.adaptive_learning.engine import build_report
from app.adaptive_learning.mastery import track_progress
from app.adaptive_learning.planner import WEEKDAYS, plan_week
from app.adaptive_learning.schemas import DataOrigin, LearnerSnapshot
from app.agents.adapters import SqlAssessmentEvidenceRepository, SqlLearnerSnapshotRepository
from app.core.errors import NotFoundError, PermissionDeniedError
from app.models import (
    Chapter,
    ClassEnrollment,
    Curriculum,
    CurriculumStatus,
    LearnerProfile,
    Prerequisite,
    StudyItemStatus,
    StudyPlan,
    StudyPlanItem,
    Topic,
    User,
)

_WEEKDAY_IDX = {day: idx for idx, day in enumerate(WEEKDAYS)}


def _run_async(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _resolve_tz(tz_name: str | None):
    if not tz_name:
        return timezone.utc
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return timezone.utc


def next_weekday_date(anchor: date, weekday_name: str | None, fallback_offset: int = 0) -> date:
    """Return `anchor` or the next calendar date matching `weekday_name` (Mon..Sun)."""
    if weekday_name not in _WEEKDAY_IDX:
        return anchor + timedelta(days=fallback_offset)
    target = _WEEKDAY_IDX[weekday_name]
    delta = (target - anchor.weekday()) % 7
    return anchor + timedelta(days=delta)


def _order_by_prerequisites(topics: list[Topic], prereq_pairs: list[tuple[uuid.UUID, uuid.UUID]]) -> list[Topic]:
    """Kahn topological sort preserving original (chapter, topic) order among ready topics."""
    by_id = {t.id: t for t in topics}
    pos = {t.id: idx for idx, t in enumerate(topics)}
    adj: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    indeg: dict[uuid.UUID, int] = {t.id: 0 for t in topics}
    for topic_id, prereq_id in prereq_pairs:
        if topic_id in by_id and prereq_id in by_id and topic_id != prereq_id:
            adj[prereq_id].append(topic_id)
            indeg[topic_id] += 1

    ready = sorted([tid for tid, d in indeg.items() if d == 0], key=lambda tid: pos[tid])
    q = deque(ready)
    ordered: list[Topic] = []
    seen: set[uuid.UUID] = set()
    while q:
        curr = q.popleft()
        if curr in seen:
            continue
        seen.add(curr)
        ordered.append(by_id[curr])
        newly_ready = []
        for nxt in adj[curr]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                newly_ready.append(nxt)
        if newly_ready:
            # Maintain deterministic (chapter, topic) ordering
            merged = sorted(list(q) + newly_ready, key=lambda tid: pos[tid])
            q = deque(merged)
    for t in topics:
        if t.id not in seen:
            ordered.append(t)
    return ordered


class StudyPlanService:
    @staticmethod
    def _accessible_topics(db: Session, user: User, curriculum_id: uuid.UUID | None) -> list[Topic]:
        enrolled_classes = list(
            db.scalars(select(ClassEnrollment.class_id).where(ClassEnrollment.student_id == user.id)).all()
        )
        cur_stmt = select(Curriculum).where(
            or_(Curriculum.status == CurriculumStatus.APPROVED.value, Curriculum.owner_id == user.id)
        )
        if curriculum_id is not None:
            cur_stmt = cur_stmt.where(Curriculum.id == curriculum_id)
        if enrolled_classes:
            cur_stmt = cur_stmt.where(
                or_(Curriculum.class_id.is_(None), Curriculum.class_id.in_(enrolled_classes), Curriculum.owner_id == user.id)
            )
        else:
            cur_stmt = cur_stmt.where(or_(Curriculum.class_id.is_(None), Curriculum.owner_id == user.id))

        curricula = list(
            db.scalars(
                cur_stmt.order_by(
                    (Curriculum.status == CurriculumStatus.APPROVED.value).desc(),
                    Curriculum.created_at.desc(),
                )
            ).all()
        )
        version_ids = [c.current_version_id for c in curricula if c.current_version_id is not None]
        if not version_ids:
            return []

        chapters = list(
            db.scalars(
                select(Chapter)
                .where(Chapter.version_id.in_(version_ids))
                .options(selectinload(Chapter.topics))
                .order_by(Chapter.position)
            ).all()
        )
        ver_pos = {vid: idx for idx, vid in enumerate(version_ids)}
        chapters.sort(key=lambda ch: (ver_pos.get(ch.version_id, 0), ch.position))
        topics = [t for ch in chapters for t in sorted(ch.topics, key=lambda tp: tp.position)]
        if not topics:
            return []

        topic_ids = [t.id for t in topics]
        prereq_rows = db.execute(
            select(Prerequisite.topic_id, Prerequisite.prerequisite_topic_id).where(
                Prerequisite.topic_id.in_(topic_ids)
            )
        ).all()
        return _order_by_prerequisites(topics, [(r[0], r[1]) for r in prereq_rows])

    @staticmethod
    def _completed_diagnostic_topics(db: Session, user: User) -> set[str]:
        rows = db.scalars(
            select(StudyPlanItem.topic_id)
            .join(StudyPlan, StudyPlanItem.plan_id == StudyPlan.id)
            .where(
                StudyPlan.learner_id == user.id,
                StudyPlanItem.status == StudyItemStatus.DONE.value,
                StudyPlanItem.topic_id.isnot(None),
                or_(
                    StudyPlanItem.title.ilike("%(diagnostic)"),
                    StudyPlanItem.title.ilike("%(diagnostic, %"),
                    StudyPlanItem.title.ilike("%, diagnostic)"),
                    StudyPlanItem.title.ilike("%, diagnostic, %"),
                ),
            )
        ).all()
        return {str(tid) for tid in rows if tid is not None}

    @staticmethod
    def generate_plan_for_student(
        db: Session,
        user: User,
        *,
        available_hours_per_week: float = 5.0,
        preferred_days: list[str] | None = None,
        curriculum_id: uuid.UUID | None = None,
    ) -> StudyPlan:
        snap_repo = SqlLearnerSnapshotRepository(db)
        ev_repo = SqlAssessmentEvidenceRepository(db)
        snap = _run_async(snap_repo.get_snapshot(str(user.id)))
        prof = db.scalar(select(LearnerProfile).where(LearnerProfile.user_id == user.id))
        if snap is None:
            snap = LearnerSnapshot(
                learner_id=str(user.id),
                raised_hands=0,
                visited_resources=0,
                announcements_viewed=0,
                discussion_participation=0,
                absence_band="Under-7",
                course="General",
                stage=prof.grade_level if prof and prof.grade_level else "MiddleSchool",
                semester="F",
                origin=DataOrigin.COGNEXA_LEARNER,
            )
        evidence = _run_async(ev_repo.list_evidence(str(user.id)))
        progress = track_progress(str(user.id), evidence)
        report = build_report(snap, progress=progress)

        topics = StudyPlanService._accessible_topics(db, user, curriculum_id)
        id_to_title = {str(t.id): t.title for t in topics}
        id_to_uuid = {str(t.id): t.id for t in topics}
        topic_ids = [str(t.id) for t in topics]
        completed_diags = StudyPlanService._completed_diagnostic_topics(db, user)

        weekly = plan_week(
            report,
            topics=topic_ids or None,
            available_days=preferred_days or ["Mon", "Wed", "Fri"],
            weekly_minutes_budget=max(0, int(round(available_hours_per_week * 60))),
            completed_diagnostic_topics=completed_diags,
        )

        # Deactivate prior active plans (never delete history)
        for old in db.scalars(select(StudyPlan).where(StudyPlan.learner_id == user.id, StudyPlan.is_active == True)).all():  # noqa: E712
            old.is_active = False

        plan = StudyPlan(learner_id=user.id, curriculum_id=curriculum_id, is_active=True)
        db.add(plan)
        db.flush()

        tz = _resolve_tz(prof.timezone if prof else None)
        local_today = datetime.now(tz).date()

        planned_rows: list[tuple[date, int, uuid.UUID | None, str, int]] = []
        for idx, sess in enumerate(weekly.sessions, start=1):
            scheduled_date = next_weekday_date(local_today, sess.day, fallback_offset=idx - 1)
            day_label = sess.day or scheduled_date.strftime("%a")
            topic_acts = [a for a in sess.activities if a.topic_id is not None]
            if len(topic_acts) <= 1:
                tid_str = topic_acts[0].topic_id if topic_acts else None
                tid = id_to_uuid.get(tid_str) if tid_str else None
                topic_label = id_to_title.get(tid_str, "Study Session") if tid_str else "Study Session"
                act_summary = ", ".join(dict.fromkeys(a.kind for a in sess.activities)) if sess.activities else "study"
                title = f"{day_label}: {topic_label} ({act_summary})"
                planned_rows.append((scheduled_date, idx, tid, title, sess.minutes))
            else:
                # Split session minutes across distinct topic activities so each StudyPlanItem has an exact topic_id & kind
                per_item, rem = divmod(sess.minutes, len(topic_acts))
                for sub_i, act in enumerate(topic_acts):
                    tid_str = act.topic_id
                    tid = id_to_uuid.get(tid_str) if tid_str else None
                    topic_label = id_to_title.get(tid_str, "Study Session") if tid_str else "Study Session"
                    item_mins = per_item + (1 if sub_i < rem else 0)
                    if item_mins <= 0:
                        continue
                    title = f"{day_label}: {topic_label} ({act.kind})"
                    planned_rows.append((scheduled_date, idx * 10 + sub_i, tid, title, item_mins))

        planned_rows.sort(key=lambda r: (r[0], r[1]))
        for pos, (sched_date, _, tid, title, mins) in enumerate(planned_rows, start=1):
            db.add(
                StudyPlanItem(
                    plan_id=plan.id,
                    topic_id=tid,
                    position=pos,
                    title=title,
                    scheduled_for=sched_date,
                    estimated_minutes=mins,
                    status=StudyItemStatus.PENDING.value,
                )
            )
        db.flush()
        db.refresh(plan)
        return db.scalar(select(StudyPlan).options(selectinload(StudyPlan.items)).where(StudyPlan.id == plan.id))  # type: ignore[return-value]

    @staticmethod
    def get_active_plan(db: Session, user: User) -> StudyPlan | None:
        return db.scalar(
            select(StudyPlan)
            .options(selectinload(StudyPlan.items))
            .where(StudyPlan.learner_id == user.id, StudyPlan.is_active == True)  # noqa: E712
            .order_by(StudyPlan.created_at.desc())
        )

    @staticmethod
    def update_item_status(db: Session, user: User, item_id: uuid.UUID, status_val: StudyItemStatus) -> StudyPlanItem:
        item = db.get(StudyPlanItem, item_id)
        if not item:
            raise NotFoundError("Study plan item not found.")
        plan = db.get(StudyPlan, item.plan_id)
        if not plan or plan.learner_id != user.id:
            raise PermissionDeniedError("Not authorized to update this study plan item.")
        item.status = status_val.value
        db.flush()
        db.refresh(item)
        return item
