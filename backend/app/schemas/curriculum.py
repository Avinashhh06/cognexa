import uuid
from datetime import datetime

from pydantic import Field

from app.models.enums import Difficulty
from app.schemas.common import RequestModel, ResponseModel


class SubjectCreate(RequestModel):
    name: str = Field(min_length=1, max_length=150)
    code: str | None = Field(default=None, max_length=30)
    description: str | None = None


class SubjectResponse(ResponseModel):
    id: uuid.UUID
    name: str
    code: str | None
    description: str | None


class TopicCreate(RequestModel):
    title: str = Field(min_length=1, max_length=250)
    description: str | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=10000)
    difficulty: Difficulty = Difficulty.INTERMEDIATE
    outcomes: list[str] = Field(default_factory=list, max_length=20)


class ChapterCreate(RequestModel):
    title: str = Field(min_length=1, max_length=250)
    summary: str | None = None
    topics: list[TopicCreate] = Field(default_factory=list, max_length=100)


class CurriculumCreate(RequestModel):
    subject_id: uuid.UUID
    title: str = Field(min_length=1, max_length=250)
    description: str | None = None
    class_id: uuid.UUID | None = None
    chapters: list[ChapterCreate] = Field(default_factory=list, max_length=100)


class CurriculumUpdate(RequestModel):
    title: str = Field(min_length=1, max_length=250)
    description: str | None = None
    change_note: str | None = Field(default=None, max_length=500)
    chapters: list[ChapterCreate] = Field(default_factory=list, max_length=100)


class TopicResponse(ResponseModel):
    id: uuid.UUID
    chapter_id: uuid.UUID
    title: str
    description: str | None
    position: int
    estimated_minutes: int | None
    difficulty: str
    outcomes: list[str] = []


class ChapterResponse(ResponseModel):
    id: uuid.UUID
    title: str
    summary: str | None
    position: int
    topics: list[TopicResponse]


class CurriculumResponse(ResponseModel):
    id: uuid.UUID
    subject_id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    description: str | None
    status: str
    current_version_id: uuid.UUID | None
    version_number: int | None = None
    chapters: list[ChapterResponse] = []
    created_at: datetime


class ModuleSummarizeRequest(RequestModel):
    document_ids: list[uuid.UUID] | None = None
    force: bool = False


class ModuleSummaryCitationResponse(ResponseModel):
    source_name: str
    document_id: str
    chunk_id: str
    excerpt: str
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    section_heading: str | None = None


class ModuleSummaryResponse(ResponseModel):
    module_id: str
    summary: str | None = None
    status: str
    source: str = "none"
    citations: list[ModuleSummaryCitationResponse] = []
    reason: str | None = None
