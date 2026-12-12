"""Assignment authoring, publication and submission."""
import uuid
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.models import (AnswerKey, Assignment, AssignmentPublication, AssignmentQuestion, QuestionOption, Rubric,
                        Submission, SubmissionAnswer, User)
from app.models.enums import AssignmentStatus, QuestionType, RoleName, SubmissionStatus
from app.schemas.assignment import (AssignmentCreate, AssignmentResponse, AssignmentUpdate, PublishRequest,
                                    QuestionStudent, QuestionTeacher, SubmissionCreate, OptionStudent, OptionTeacher)
from app.security.deps import has_role
from app.security.tokens import now
from app.services import access
from app.services.audit import audit

_LOAD = (selectinload(Assignment.questions).selectinload(AssignmentQuestion.options),
         selectinload(Assignment.questions).selectinload(AssignmentQuestion.answer_key),
         selectinload(Assignment.questions).selectinload(AssignmentQuestion.rubric),
         selectinload(Assignment.publications))


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=now().tzinfo)


class AssignmentService:
    def __init__(self, db: Session):
        self.db = db

    # ---- authoring -------------------------------------------------
    def create(self, data: AssignmentCreate, actor: User, run_id: uuid.UUID | None = None) -> Assignment:
        a = Assignment(title=data.title, instructions=data.instructions, created_by=actor.id, class_id=data.class_id,
                       curriculum_id=data.curriculum_id, topic_id=data.topic_id, difficulty=data.difficulty.value,
                       max_score=sum(q.points for q in data.questions), generated_by_run_id=run_id)
        self.db.add(a)
        self.db.flush()
        for pos, q in enumerate(data.questions, 1):
            row = AssignmentQuestion(assignment_id=a.id, position=pos, question_type=q.question_type.value,
                                     prompt=q.prompt, points=q.points, topic_id=q.topic_id, explanation=q.explanation)
            self.db.add(row)
            self.db.flush()
            correct: list[str] = []
            for opos, o in enumerate(q.options, 1):
                opt = QuestionOption(question_id=row.id, position=opos, text=o.text)
                self.db.add(opt)
                self.db.flush()
                if o.is_correct:
                    correct.append(str(opt.id))
            if correct or q.reference_answer:
                self.db.add(AnswerKey(question_id=row.id, correct_option_ids=correct, reference_answer=q.reference_answer))
            if q.rubric_criteria:
                self.db.add(Rubric(question_id=row.id, criteria=q.rubric_criteria))
        audit(self.db, "assignment.create", actor.id, "assignment", a.id)
        self.db.flush()
        return self.load(a.id)

    def load(self, assignment_id: uuid.UUID) -> Assignment:
        a = self.db.scalar(select(Assignment).where(Assignment.id == assignment_id).options(*_LOAD))
        if a is None:
            raise NotFoundError("Assignment not found")
        return a

    def is_manager(self, a: Assignment, actor: User) -> bool:
        return a.created_by == actor.id or has_role(actor, RoleName.PLATFORM_ADMIN) or (
            has_role(actor, RoleName.INSTITUTION_ADMIN) and access.shares_institution(self.db, actor.id, a.created_by))

    def _student_can_see(self, a: Assignment, actor: User) -> bool:
        if a.status != AssignmentStatus.PUBLISHED.value:
            return False
        pubs = [p for p in a.publications if p.is_active]
        if not pubs:
            return False
        return any(p.class_id is None or access.is_enrolled(self.db, actor.id, p.class_id) for p in pubs)

    def get_for(self, assignment_id: uuid.UUID, actor: User) -> tuple[Assignment, bool]:
        """Return (assignment, include_answer_keys). 404 on no access to avoid leaking existence."""
        a = self.load(assignment_id)
        if self.is_manager(a, actor):
            return a, True
        if has_role(actor, RoleName.STUDENT) and self._student_can_see(a, actor):
            return a, False
        raise NotFoundError("Assignment not found")

    def list_for(self, actor: User) -> list[tuple[Assignment, bool]]:
        q = select(Assignment).options(*_LOAD).order_by(Assignment.created_at.desc())
        out: list[tuple[Assignment, bool]] = []
        if has_role(actor, RoleName.PLATFORM_ADMIN):
            return [(a, True) for a in self.db.scalars(q)]
        for a in self.db.scalars(q.where(or_(Assignment.created_by == actor.id, Assignment.status == "published"))):
            if self.is_manager(a, actor):
                out.append((a, True))
            elif has_role(actor, RoleName.STUDENT) and self._student_can_see(a, actor):
                out.append((a, False))
        return out

    def update(self, assignment_id: uuid.UUID, data: AssignmentUpdate, actor: User) -> Assignment:
        a = self.load(assignment_id)
        if not self.is_manager(a, actor):
            raise NotFoundError("Assignment not found")
        if a.status != AssignmentStatus.DRAFT.value:
            raise ConflictError("Only draft assignments can be edited")
        for k, v in data.model_dump(exclude_unset=True).items():
            setattr(a, k, v.value if hasattr(v, "value") else v)
        audit(self.db, "assignment.update", actor.id, "assignment", a.id)
        self.db.flush()
        return a

    def publish(self, assignment_id: uuid.UUID, data: PublishRequest, actor: User) -> Assignment:
        a = self.load(assignment_id)
        if not self.is_manager(a, actor):
            raise NotFoundError("Assignment not found")
        if not a.questions:
            raise ConflictError("Cannot publish an assignment with no questions")
        if a.status == AssignmentStatus.ARCHIVED.value:
            raise ConflictError("Archived assignments cannot be published")
        a.status = AssignmentStatus.PUBLISHED.value
        self.db.add(AssignmentPublication(assignment_id=a.id, class_id=data.class_id or a.class_id, published_by=actor.id,
                                          published_at=now(), due_at=data.due_at))
        audit(self.db, "assignment.publish", actor.id, "assignment", a.id)
        self.db.flush()
        self.db.expire(a, ["publications"])
        return self.load(a.id)

    # ---- submission --------------------------------------------------
    def submit(self, assignment_id: uuid.UUID, data: SubmissionCreate, actor: User) -> Submission:
        a, _ = self.get_for(assignment_id, actor)  # enforces visibility; students only reach published+enrolled
        if not has_role(actor, RoleName.STUDENT):
            raise PermissionDeniedError("Only students can submit")
        due = [p.due_at for p in a.publications if p.is_active and p.due_at]
        if due and all(_aware(d) < now() for d in due):
            raise ConflictError("Submission deadline has passed")
        qmap = {q.id: q for q in a.questions}
        seen: set[uuid.UUID] = set()
        for ans in data.answers:
            q = qmap.get(ans.question_id)
            if q is None:
                raise ConflictError("Answer references a question outside this assignment")
            if ans.question_id in seen:
                raise ConflictError("Duplicate answer for a question")
            seen.add(ans.question_id)
            valid = {o.id for o in q.options}
            if not set(ans.selected_option_ids) <= valid:
                raise ConflictError("Selected option does not belong to the question")
            if q.question_type in (QuestionType.MCQ.value, QuestionType.TRUE_FALSE.value) and len(ans.selected_option_ids) > 1:
                raise ConflictError("Only one option may be selected for this question type")
        last = self.db.scalar(select(Submission.attempt_number).where(
            Submission.assignment_id == a.id, Submission.student_id == actor.id).order_by(Submission.attempt_number.desc()))
        sub = Submission(assignment_id=a.id, student_id=actor.id, attempt_number=(last or 0) + 1,
                         status=SubmissionStatus.SUBMITTED.value, submitted_at=now())
        self.db.add(sub)
        self.db.flush()
        for ans in data.answers:
            self.db.add(SubmissionAnswer(submission_id=sub.id, question_id=ans.question_id,
                                         selected_option_ids=[str(i) for i in ans.selected_option_ids], answer_text=ans.answer_text))
        audit(self.db, "submission.create", actor.id, "submission", sub.id)
        self.db.flush()
        self.db.refresh(sub)
        return sub

    def get_submission(self, submission_id: uuid.UUID, actor: User) -> Submission:
        sub = self.db.scalar(select(Submission).where(Submission.id == submission_id).options(selectinload(Submission.answers)))
        if sub is None:
            raise NotFoundError("Submission not found")
        a = self.db.get(Assignment, sub.assignment_id)
        if sub.student_id == actor.id or self.is_manager(a, actor):
            return sub
        raise NotFoundError("Submission not found")  # students never see others' work


def to_response(a: Assignment, include_keys: bool) -> AssignmentResponse:
    qs: list[QuestionStudent | QuestionTeacher] = []
    for q in a.questions:
        base = dict(id=q.id, position=q.position, question_type=q.question_type, prompt=q.prompt, points=q.points, topic_id=q.topic_id)
        if include_keys:
            correct = set(q.answer_key.correct_option_ids) if q.answer_key else set()
            qs.append(QuestionTeacher(**base, explanation=q.explanation,
                                      reference_answer=q.answer_key.reference_answer if q.answer_key else None,
                                      rubric_criteria=q.rubric.criteria if q.rubric else None,
                                      options=[OptionTeacher(id=o.id, position=o.position, text=o.text, is_correct=str(o.id) in correct) for o in q.options]))
        else:
            qs.append(QuestionStudent(**base, options=[OptionStudent(id=o.id, position=o.position, text=o.text) for o in q.options]))
    return AssignmentResponse(id=a.id, title=a.title, instructions=a.instructions, created_by=a.created_by, class_id=a.class_id,
                              curriculum_id=a.curriculum_id, topic_id=a.topic_id, status=a.status, difficulty=a.difficulty,
                              max_score=a.max_score, questions=qs, created_at=a.created_at)
