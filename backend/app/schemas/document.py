"""Schemas for documents, ingestion jobs, and RAG retrieval."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.schemas.common import RequestModel, ResponseModel


class DocumentVersionResponse(ResponseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    version_number: int
    filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    created_at: datetime


class DocumentResponse(ResponseModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    institution_id: uuid.UUID | None
    subject_id: uuid.UUID | None
    title: str
    doc_type: str
    status: str
    created_at: datetime
    updated_at: datetime
    versions: list[DocumentVersionResponse] = []


class IngestionJobResponse(ResponseModel):
    id: uuid.UUID
    document_version_id: uuid.UUID
    requested_by: uuid.UUID
    status: str
    celery_task_id: str | None
    attempts: int
    chunks_created: int
    error: str | None
    created_at: datetime
    updated_at: datetime


class IngestRequest(RequestModel):
    force: bool = False


class RagQueryRequest(RequestModel):
    query: str = Field(min_length=1, max_length=2000)
    subject: str | None = None
    topic: str | None = None
    document_ids: list[uuid.UUID] | None = None
    top_k: int = Field(default=8, ge=1, le=30)
    mode: str = Field(default="hybrid", pattern="^(dense|sparse|hybrid)$")


class CitationResponse(ResponseModel):
    source_name: str
    document_id: str
    chunk_id: str
    excerpt: str
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    section_heading: str | None = None


class RagPassageResponse(ResponseModel):
    chunk_id: str
    document_id: str
    text: str
    score: float
    citation: CitationResponse


class RagQueryResponse(ResponseModel):
    query: str
    sufficient_evidence: bool
    no_answer_reason: str | None = None
    total_tokens: int
    passages: list[RagPassageResponse]
    citations: list[CitationResponse]
