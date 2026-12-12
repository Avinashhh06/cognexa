"""Submission evaluation service: deterministic objective grading + AI subjective grading + mastery updates."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.adaptive_learning.mastery import track_progress
from app.adaptive_learning.schemas import DataOrigin, MasteryEvidence
from app.agents.workflows.assessment_evaluation_workflow import QuestionItem, run_assessment_evaluation
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.models import (
    AnswerKey,
    Assignment,
    AssignmentQuestion,
    Evaluation,
    EvaluationFeedback,
    MasteryRecord,
    QuestionOption,
    RoleName,
    Rubric,
    Submission,
    SubmissionStatus,
    User,
)
from app.security.deps import has_role
from app.services.ai_ops import AgentRunService
from app.services.inference import get_gateway


_DIFF_TO_EVIDENCE = {
    "beginner": "foundational",
    "intermediate": "core",
    "advanced": "extension",
}


def _attach_submission_metadata(ev: Evaluation, sub: Submission, asgn: Assignment) -> Evaluation:
    ev.assignment_id = asgn.id  # type: ignore[attr-defined]
    ev.assignment_title = asgn.title  # type: ignore[attr-defined]
    ev.submitted_at = sub.submitted_at  # type: ignore[attr-defined]
    ev.submission_status = sub.status  # type: ignore[attr-defined]
    return ev


def _run_async(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


class EvaluationService:
    @staticmethod
    def evaluate_submission(db: Session, user: User, submission_id: uuid.UUID) -> Evaluation:
        sub = db.scalar(
            select(Submission)
            .options(selectinload(Submission.answers), selectinload(Submission.evaluation))
            .where(Submission.id == submission_id)
        )
        if not sub:
            raise NotFoundError("Submission not found.")
        asgn = db.scalar(
            select(Assignment)
            .options(selectinload(Assignment.questions).selectinload(AssignmentQuestion.options))
            .where(Assignment.id == sub.assignment_id)
        )
        if not asgn:
            raise NotFoundError("Assignment not found.")

        is_manager = has_role(user, RoleName.PLATFORM_ADMIN, RoleName.INSTITUTION_ADMIN) or (
            has_role(user, RoleName.TEACHER) and asgn.created_by == user.id
        )
        is_owner_student = sub.student_id == user.id
        if not (is_manager or is_owner_student):
            raise NotFoundError("Submission not found.")
        if sub.evaluation is not None:
            raise ConflictError("Submission has already been evaluated.")

        ans_map = {a.question_id: a for a in sub.answers}
        items: list[QuestionItem] = []
        for q in asgn.questions:
            ans = ans_map.get(q.id)
            key = db.scalar(select(AnswerKey).where(AnswerKey.question_id == q.id))
            rubric = db.scalar(select(Rubric).where(Rubric.question_id == q.id))
            correct_ids = [str(x) for x in (key.correct_option_ids or [])] if key else []
            items.append(
                {
                    "question_id": str(q.id),
                    "question_type": q.question_type,
                    "prompt": q.prompt,
                    "points": float(q.points),
                    "correct_option_ids": correct_ids,
                    "selected_option_ids": list(ans.selected_option_ids) if ans else [],
                    "answer_text": ans.answer_text if ans else None,
                    "reference_answer": key.reference_answer if key else None,
                    "rubric_criteria": rubric.criteria if rubric else None,
                }
            )

        run = AgentRunService.create_run(
            db,
            agent_name="assessment_evaluator",
            requested_by=user.id,
            input_payload={"submission_id": str(sub.id), "question_count": len(items)},
        )
        gateway = get_gateway()
        try:
            state = _run_async(run_assessment_evaluation(submission_id=str(sub.id), items=items, gateway=gateway))
        except Exception as exc:
            AgentRunService.fail_run(db, run, error=str(exc))
            raise

        usage = state.get("usage") or {}
        AgentRunService.complete_run(
            db,
            run,
            output_payload={"total_score": state["total_score"], "max_score": state["max_score"]},
            model=usage.get("model"),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )

        ev = Evaluation(
            submission_id=sub.id,
            score=float(state["total_score"]),
            max_score=float(state["max_score"]),
            evaluator=state.get("evaluator", "auto"),
            agent_run_id=run.id,
            summary=f"Scored {state['total_score']} / {state['max_score']}.",
        )
        db.add(ev)
        db.flush()

        for g in state.get("graded_items", []):
            db.add(
                EvaluationFeedback(
                    evaluation_id=ev.id,
                    question_id=uuid.UUID(g["question_id"]),
                    points_awarded=float(g["points_awarded"]),
                    is_correct=g["is_correct"],
                    comment=g["comment"],
                )
            )

        sub.status = SubmissionStatus.EVALUATED.value

        # Update MasteryRecord ONLY from real assessment evidence when assignment is linked to a topic
        if asgn.topic_id is not None and ev.max_score > 0:
            rec = db.scalar(
                select(MasteryRecord).where(
                    MasteryRecord.learner_id == sub.student_id,
                    MasteryRecord.topic_id == asgn.topic_id,
                )
            )
            frac = max(0.0, min(1.0, ev.score / ev.max_score))
            evidence = [
                MasteryEvidence(
                    learner_id=str(sub.student_id),
                    topic_id=str(asgn.topic_id),
                    score_fraction=frac,
                    max_points=ev.max_score,
                    assessed_at=datetime.now(timezone.utc),
                    difficulty=_DIFF_TO_EVIDENCE.get(asgn.difficulty, "core"),
                    origin=DataOrigin.COGNEXA_LEARNER,
                )
            ]
            prog_list = track_progress(str(sub.student_id), evidence)
            new_mastery = float(prog_list[0].mastery_estimate or frac) if prog_list else frac
            prior_att = rec.attempts if rec else 0
            new_conf = min(1.0, (prior_att + 1) / 5.0)
            if rec is None:
                rec = MasteryRecord(
                    learner_id=sub.student_id,
                    topic_id=asgn.topic_id,
                    mastery=new_mastery,
                    confidence=new_conf,
                    attempts=1,
                    last_assessed_at=datetime.now(timezone.utc),
                )
                db.add(rec)
            else:
                # Blend prior mastery with new recency-weighted estimate
                rec.mastery = round((rec.mastery * prior_att + new_mastery) / (prior_att + 1), 4)
                rec.confidence = new_conf
                rec.attempts = prior_att + 1
                rec.last_assessed_at = datetime.now(timezone.utc)

        db.flush()
        db.refresh(ev)
        return _attach_submission_metadata(ev, sub, asgn)

    @staticmethod
    def list_my_results(db: Session, user: User) -> list[Evaluation]:
        stmt = (
            select(Evaluation, Submission, Assignment)
            .join(Submission, Evaluation.submission_id == Submission.id)
            .join(Assignment, Submission.assignment_id == Assignment.id)
            .options(selectinload(Evaluation.feedback))
            .where(Submission.student_id == user.id)
            .order_by(Evaluation.created_at.desc())
        )
        rows = db.execute(stmt).all()
        return [_attach_submission_metadata(ev, sub, asgn) for ev, sub, asgn in rows]
