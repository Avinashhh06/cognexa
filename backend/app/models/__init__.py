"""Import every model so Base.metadata is complete (Alembic autogenerate + create_all)."""
from app.models.ai_ops import AgentEvent, AgentRun, AuditLog, Notification, TeacherReview, TutorMessage, TutorSession
from app.models.enums import (
    AssignmentStatus,
    CurriculumStatus,
    Difficulty,
    JobStatus,
    MessageRole,
    QuestionType,
    ReviewDecision,
    RoleName,
    StudyItemStatus,
    SubmissionStatus,
)
from app.models.academic import Chapter, Curriculum, CurriculumVersion, LearningOutcome, Prerequisite, Subject, Topic
from app.models.assessment import (
    Evaluation, EvaluationFeedback, LearningRecommendation, MasteryRecord, StudyPlan, StudyPlanItem,
    Submission, SubmissionAnswer,
)
from app.models.assignments import (
    AnswerKey, Assignment, AssignmentPublication, AssignmentQuestion, QuestionOption, Rubric,
)
from app.models.identity import (
    ClassEnrollment, Institution, Membership, RefreshToken, Role, SchoolClass, User, UserRole,
)
from app.models.knowledge import Document, DocumentChunk, DocumentVersion, IngestionJob
from app.models.learner import EngagementSnapshot, LearnerGoal, LearnerPreference, LearnerProfile, LearnerSkill

__all__ = [n for n in dir() if n[0].isupper()]
