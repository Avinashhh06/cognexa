import uuid
from datetime import datetime
from typing import Self

from pydantic import Field, model_validator

from app.models.enums import Difficulty, QuestionType
from app.schemas.common import RequestModel, ResponseModel


class OptionCreate(RequestModel):
    text: str = Field(min_length=1, max_length=2000)
    is_correct: bool = False


class QuestionSchema(RequestModel):
    """Question as authored (teacher/agent input). Immutable once the assignment is published."""
    question_type: QuestionType
    prompt: str = Field(min_length=1)
    points: float = Field(default=1.0, gt=0, le=1000)
    topic_id: uuid.UUID | None = None
    explanation: str | None = None
    options: list[OptionCreate] = Field(default_factory=list, max_length=10)
    reference_answer: str | None = None
    rubric_criteria: list[dict] | None = None  # [{name, description, max_points}]

    @model_validator(mode="after")
    def _check(self) -> Self:
        correct = sum(o.is_correct for o in self.options)
        t = self.question_type
        if t in (QuestionType.MCQ, QuestionType.TRUE_FALSE):
            if len(self.options) < 2 or correct != 1:
                raise ValueError(f"{t.value} needs >=2 options and exactly 1 correct")
        elif t == QuestionType.MULTI_SELECT:
            if len(self.options) < 2 or correct < 1:
                raise ValueError("multi_select needs >=2 options and >=1 correct")
        elif self.options:
            raise ValueError(f"{t.value} must not have options")
        return self


class AssignmentCreate(RequestModel):
    title: str = Field(min_length=1, max_length=250)
    instructions: str | None = None
    class_id: uuid.UUID | None = None
    curriculum_id: uuid.UUID | None = None
    topic_id: uuid.UUID | None = None
    difficulty: Difficulty = Difficulty.INTERMEDIATE
    questions: list[QuestionSchema] = Field(min_length=1, max_length=200)


class AssignmentUpdate(RequestModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    instructions: str | None = None
    difficulty: Difficulty | None = None


class PublishRequest(RequestModel):
    class_id: uuid.UUID | None = None
    due_at: datetime | None = None


class OptionStudent(ResponseModel):
    id: uuid.UUID
    position: int
    text: str


class OptionTeacher(OptionStudent):
    is_correct: bool


class QuestionStudent(ResponseModel):
    id: uuid.UUID
    position: int
    question_type: str
    prompt: str
    points: float
    topic_id: uuid.UUID | None
    options: list[OptionStudent]


class QuestionTeacher(QuestionStudent):
    options: list[OptionTeacher]  # type: ignore[assignment]
    explanation: str | None
    reference_answer: str | None
    rubric_criteria: list[dict] | None


class AssignmentResponse(ResponseModel):
    id: uuid.UUID
    title: str
    instructions: str | None
    created_by: uuid.UUID
    class_id: uuid.UUID | None
    curriculum_id: uuid.UUID | None
    topic_id: uuid.UUID | None
    status: str
    difficulty: str
    max_score: float
    questions: list[QuestionStudent | QuestionTeacher]
    created_at: datetime


class AnswerCreate(RequestModel):
    question_id: uuid.UUID
    selected_option_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    answer_text: str | None = Field(default=None, max_length=20000)


class SubmissionCreate(RequestModel):
    answers: list[AnswerCreate] = Field(min_length=1)


class AnswerResponse(ResponseModel):
    question_id: uuid.UUID
    selected_option_ids: list[uuid.UUID]
    answer_text: str | None


class SubmissionResponse(ResponseModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    student_id: uuid.UUID
    attempt_number: int
    status: str
    submitted_at: datetime | None
    answers: list[AnswerResponse]
