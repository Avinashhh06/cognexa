"""Pydantic v2 models for COGNEXA RAG. Shared across all stages."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal["pdf", "docx", "pptx", "txt", "md", "html", "csv", "xlsx"]
ElementType = Literal["heading", "paragraph", "list", "table", "code", "notes", "title"]
ContentType = Literal["text", "table", "code", "mixed"]


class ExtractionWarning(BaseModel):
    code: str
    message: str
    location: str | None = None  # e.g. "page 3", "slide 2", "sheet Grades"


class DocumentMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: str
    subject: str | None = None
    topic: str | None = None
    language: str | None = None
    version: int = Field(1, ge=1)
    content_hash: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class ParsedElement(BaseModel):
    """One structural unit of a parsed document, with its own location."""
    element_type: ElementType
    content: str
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    section_heading: str | None = None
    heading_path: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ParsedDocument(BaseModel):
    document_id: str
    source_name: str
    source_type: SourceType
    title: str | None = None
    elements: list[ParsedElement]
    metadata: dict[str, Any] = Field(default_factory=dict)
    extraction_warnings: list[ExtractionWarning] = Field(default_factory=list)


class DocumentChunk(BaseModel):
    chunk_id: str
    document_id: str
    tenant_id: str
    version: int = 1
    source_name: str
    source_type: SourceType
    content: str
    token_count: int
    ordinal: int
    heading_path: list[str] = Field(default_factory=list)
    page_start: int | None = None
    page_end: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    content_type: ContentType = "text"
    subject: str | None = None
    topic: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ParentChunk(DocumentChunk):
    child_ids: list[str] = Field(default_factory=list)


class ChildChunk(DocumentChunk):
    parent_id: str


class EmbeddingRecord(BaseModel):
    chunk_id: str
    model: str
    dimension: int
    vector: list[float]
    content_hash: str


class RetrievalQuery(BaseModel):
    """tenant_id is REQUIRED: unrestricted cross-tenant retrieval is not possible."""
    query_text: str
    tenant_id: str
    document_ids: list[str] | None = None
    subject: str | None = None
    topic: str | None = None
    top_k: int = Field(20, ge=1, le=200)
    mode: Literal["dense", "sparse", "hybrid"] = "hybrid"


class RetrievedChunk(BaseModel):
    chunk: ChildChunk
    score: float
    retrieval_source: Literal["dense", "sparse", "fused"] = "fused"


class RerankedResult(BaseModel):
    retrieved: RetrievedChunk
    rerank_score: float


class Citation(BaseModel):
    source_name: str
    document_id: str
    chunk_id: str
    excerpt: str
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    section_heading: str | None = None


class CitationValidation(BaseModel):
    citation: Citation
    valid: bool
    reasons: list[str] = Field(default_factory=list)


class ContextPassage(BaseModel):
    chunk_id: str
    parent_id: str
    text: str  # parent-expanded evidence (retrieved, NOT model-generated)
    token_count: int
    score: float
    citation: Citation


class GroundedContext(BaseModel):
    """Contract object consumed by Account 3. Evidence only; no generated text."""
    query: str
    tenant_id: str
    passages: list[ContextPassage]
    citations: list[Citation]
    sufficient_evidence: bool
    no_answer_reason: str | None = None
    total_tokens: int = 0


class IngestionResult(BaseModel):
    document_id: str
    status: Literal["pending", "parsed", "chunked", "embedded", "indexed", "failed"]
    version: int = 1
    content_hash: str | None = None
    parent_count: int = 0
    child_count: int = 0
    warnings: list[ExtractionWarning] = Field(default_factory=list)
    error: str | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
