"""Celery background tasks with retry policies and PostgreSQL session management."""
from __future__ import annotations

import uuid

from app.celery_app import celery_app
from app.core.logging import get_logger
from app.database.session import get_session_factory
from app.models import Document, DocumentVersion, IngestionJob
from app.services.documents import DocumentService

log = get_logger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=10)
def ingest_document_task(self, job_id: str, force: bool = False) -> dict:
    """Execute document ingestion in a Celery worker."""
    with get_session_factory()() as db:
        job = db.get(IngestionJob, uuid.UUID(job_id))
        if not job:
            return {"status": "not_found", "job_id": job_id}
        ver = db.get(DocumentVersion, job.document_version_id)
        doc = db.get(Document, ver.document_id) if ver else None
        if not ver or not doc:
            job.status = "failed"
            job.error = "Document or version not found."
            db.commit()
            return {"status": "failed", "job_id": job_id}
        try:
            DocumentService.execute_ingestion_job(db, job, doc, ver, force=force)
            db.commit()
            return {"status": job.status, "job_id": job_id, "chunks_created": job.chunks_created}
        except Exception as exc:
            db.rollback()
            log.warning("celery_ingest_retry", extra={"job_id": job_id, "error": str(exc)})
            raise self.retry(exc=exc)
