from fastapi import APIRouter
from sqlalchemy import func, select

from app.models import Evaluation, LearnerProfile, MasteryRecord, Submission
from app.models.enums import RoleName
from app.schemas.learner import LearnerProfileResponse, LearnerProfileUpdate, MasteryResponse, ProgressResponse
from app.security.deps import CurrentUser, DbSession, require_roles
from fastapi import Depends

router = APIRouter(prefix="/learners/me", tags=["learners"])
Student = Depends(require_roles(RoleName.STUDENT))


def _profile(db, user) -> LearnerProfile:
    p = db.scalar(select(LearnerProfile).where(LearnerProfile.user_id == user.id))
    if p is None:
        p = LearnerProfile(user_id=user.id)
        db.add(p)
        db.flush()
    return p


@router.get("/profile", response_model=LearnerProfileResponse)
def get_profile(db: DbSession, user=Student):
    return _profile(db, user)


@router.patch("/profile", response_model=LearnerProfileResponse)
def patch_profile(body: LearnerProfileUpdate, db: DbSession, user=Student):
    p = _profile(db, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None or k in ("grade_level", "bio"):
            setattr(p, k, v)
    db.flush()
    return p


@router.get("/mastery", response_model=list[MasteryResponse])
def mastery(db: DbSession, user=Student):
    return list(db.scalars(select(MasteryRecord).where(MasteryRecord.learner_id == user.id)))


@router.get("/progress", response_model=ProgressResponse)
def progress(db: DbSession, user=Student):
    total = db.scalar(select(func.count()).select_from(Submission).where(Submission.student_id == user.id)) or 0
    rows = db.execute(select(Evaluation.score, Evaluation.max_score).join(Submission, Submission.id == Evaluation.submission_id)
                      .where(Submission.student_id == user.id)).all()
    pcts = [s / m * 100 for s, m in rows if m]
    m = db.execute(select(func.avg(MasteryRecord.mastery), func.count()).where(MasteryRecord.learner_id == user.id)).one()
    return ProgressResponse(submissions_total=total, submissions_evaluated=len(rows),
                            average_score_pct=round(sum(pcts) / len(pcts), 2) if pcts else None,
                            average_mastery=round(float(m[0]), 4) if m[0] is not None else None, topics_tracked=m[1])
