"""Document upload, ingestion, and RAG retrieval API endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.models import RoleName
from app.schemas.document import (
    CitationResponse,
    DocumentResponse,
    IngestionJobResponse,
    IngestRequest,
    RagPassageResponse,
    RagQueryRequest,
    RagQueryResponse,
)
from app.security.deps import CurrentUser, DbSession, require_roles
from app.services.documents import DocumentService

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    user: CurrentUser,
    db: DbSession,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    doc_type: str = Form(default="syllabus"),
    subject_id: uuid.UUID | None = Form(default=None),
    institution_id: uuid.UUID | None = Form(default=None),
    auto_ingest: bool = Form(default=True),
):
    data = await file.read()
    doc = DocumentService.upload_document(
        db,
        user,
        filename=file.filename or "document.txt",
        mime_type=file.content_type or "application/octet-stream",
        data=data,
        title=title,
        doc_type=doc_type,
        subject_id=subject_id,
        institution_id=institution_id,
    )
    if auto_ingest:
        DocumentService.create_ingestion_job(db, user, doc.id, force=False)
        db.refresh(doc)
    return doc


@router.get("", response_model=list[DocumentResponse])
def list_documents(user: CurrentUser, db: DbSession, subject_id: uuid.UUID | None = None):
    return DocumentService.list_documents(db, user, subject_id=subject_id)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: uuid.UUID, user: CurrentUser, db: DbSession):
    return DocumentService.get_document(db, user, document_id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: uuid.UUID, user: CurrentUser, db: DbSession):
    DocumentService.delete_document(db, user, document_id)


@router.post("/{document_id}/ingest", response_model=IngestionJobResponse, status_code=status.HTTP_202_ACCEPTED)
def ingest_document(document_id: uuid.UUID, body: IngestRequest, user: CurrentUser, db: DbSession):
    return DocumentService.create_ingestion_job(db, user, document_id, force=body.force)


@router.get("/ingestion-jobs/{job_id}", response_model=IngestionJobResponse)
def get_ingestion_job(job_id: uuid.UUID, user: CurrentUser, db: DbSession):
    return DocumentService.get_ingestion_job(db, user, job_id)


@router.post(
    "/rag/query",
    response_model=RagQueryResponse,
    dependencies=[Depends(require_roles(RoleName.TEACHER, RoleName.INSTITUTION_ADMIN, RoleName.PLATFORM_ADMIN))],
)
def query_rag(body: RagQueryRequest, user: CurrentUser, db: DbSession):
    ctx = DocumentService.query_knowledge(
        db,
        user,
        query=body.query,
        subject=body.subject,
        topic=body.topic,
        document_ids=body.document_ids,
        top_k=body.top_k,
        mode=body.mode,
    )
    return RagQueryResponse(
        query=ctx.query,
        sufficient_evidence=ctx.sufficient_evidence,
        no_answer_reason=ctx.no_answer_reason,
        total_tokens=ctx.total_tokens,
        passages=[
            RagPassageResponse(
                chunk_id=p.chunk_id,
                document_id=p.citation.document_id,
                text=p.text,
                score=p.score,
                citation=CitationResponse(
                    source_name=p.citation.source_name,
                    document_id=p.citation.document_id,
                    chunk_id=p.citation.chunk_id,
                    excerpt=p.citation.excerpt,
                    page_number=p.citation.page_number,
                    slide_number=p.citation.slide_number,
                    sheet_name=p.citation.sheet_name,
                    section_heading=p.citation.section_heading,
                ),
            )
            for p in ctx.passages
        ],
        citations=[
            CitationResponse(
                source_name=c.source_name,
                document_id=c.document_id,
                chunk_id=c.chunk_id,
                excerpt=c.excerpt,
                page_number=c.page_number,
                slide_number=c.slide_number,
                sheet_name=c.sheet_name,
                section_heading=c.section_heading,
            )
            for c in ctx.citations
        ],
    )
