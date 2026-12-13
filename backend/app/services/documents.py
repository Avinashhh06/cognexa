"""Document management, PostgreSQL-backed RAG repository, and ingestion orchestration."""
from __future__ import annotations

import asyncio
import hashlib
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Sequence

from qdrant_client import QdrantClient
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config.settings import get_settings
from app.core.errors import AppError, NotFoundError, PermissionDeniedError
from app.core.logging import get_logger
from app.database.session import get_session_factory
from app.models import (
    Document,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
    Membership,
    RoleName,
    Subject,
    User,
)
from app.rag.config import EmbeddingConfig, RagConfig, RetrievalConfig
from app.rag.models import DocumentMetadata, GroundedContext, IngestionResult, RetrievalQuery
from app.rag.service import RagService
from app.rag.store import InMemoryVectorStore, MilvusIndex, QdrantIndex, VectorStore, create_milvus_client
from app.security.deps import has_role
from app.services.inference import get_gateway
from app.services.inference.adapters import RagInferenceAdapter

log = get_logger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".txt", ".md", ".markdown", ".html", ".htm", ".csv", ".xlsx"}


def resolve_tenant_id(institution_id: uuid.UUID | None, owner_id: uuid.UUID | None = None) -> str:
    if institution_id is not None:
        return str(institution_id)
    if owner_id is not None:
        return f"user:{owner_id}"
    return "global"


def _user_institution_ids(db: Session, user: User) -> list[uuid.UUID]:
    rows = db.scalars(select(Membership.institution_id).where(Membership.user_id == user.id)).all()
    return list(rows)


class SqlDocumentRepository:
    """PostgreSQL-backed DocumentRepository implementing app.rag.interfaces.DocumentRepository."""

    def __init__(self, session_factory=None) -> None:
        self._session_factory = session_factory or get_session_factory()

    async def get_ingestion_status(self, document_id: str, tenant_id: str) -> IngestionResult | None:
        return await asyncio.to_thread(self._get_sync, document_id, tenant_id)

    def _get_sync(self, document_id: str, tenant_id: str) -> IngestionResult | None:
        try:
            doc_uuid = uuid.UUID(document_id)
        except ValueError:
            return None
        with self._session_factory() as db:
            doc = db.scalar(
                select(Document)
                .options(selectinload(Document.versions))
                .where(Document.id == doc_uuid)
            )
            if not doc:
                return None
            if resolve_tenant_id(doc.institution_id, doc.owner_id) != tenant_id:
                return None
            latest = max(doc.versions, key=lambda v: v.version_number, default=None)
            if not latest:
                return None
            job = db.scalar(
                select(IngestionJob)
                .where(IngestionJob.document_version_id == latest.id)
                .order_by(IngestionJob.created_at.desc())
            )
            status_map = {
                "pending": "pending",
                "running": "parsed",
                "succeeded": "indexed",
                "failed": "failed",
            }
            st = status_map.get(job.status if job else doc.status, "pending")
            if doc.status == "indexed":
                st = "indexed"
            return IngestionResult(
                document_id=str(doc.id),
                status=st,
                version=latest.version_number,
                content_hash=latest.sha256,
                child_count=job.chunks_created if job else 0,
                error=job.error if job else None,
            )

    async def save_ingestion_status(self, tenant_id: str, result: IngestionResult) -> None:
        await asyncio.to_thread(self._save_sync, tenant_id, result)

    def _save_sync(self, tenant_id: str, result: IngestionResult) -> None:
        try:
            doc_uuid = uuid.UUID(result.document_id)
        except ValueError:
            return
        with self._session_factory() as db:
            doc = db.get(Document, doc_uuid)
            if not doc:
                return
            if result.status == "indexed":
                doc.status = "indexed"
            elif result.status == "failed":
                doc.status = "failed"
            else:
                doc.status = "processing"
            db.commit()


_rag_service_singleton: RagService | None = None


def get_rag_service(*, force_in_memory: bool | None = None) -> RagService:
    global _rag_service_singleton
    if _rag_service_singleton is not None and force_in_memory is None:
        return _rag_service_singleton

    s = get_settings()
    backend = s.vector_store_backend.lower()
    sparse_strategy = "none" if s.rag_sparse_strategy.lower() == "none" else "hashed_ip"
    use_mem = force_in_memory if force_in_memory is not None else (s.qdrant_in_memory or s.environment == "test")
    emb_cfg = EmbeddingConfig(model=s.openai_embedding_model, dimension=s.rag_embedding_dimension)
    cfg = RagConfig(embedding=emb_cfg, retrieval=RetrievalConfig(sparse_strategy=sparse_strategy))

    index: VectorStore
    if backend == "memory":
        index = InMemoryVectorStore(emb_cfg)
    elif backend == "milvus" and not use_mem:
        m_client = create_milvus_client(uri=s.milvus_uri, token=s.milvus_token)
        index = MilvusIndex(client=m_client, embedding=emb_cfg, sparse_strategy=sparse_strategy)
    else:
        if use_mem:
            client = QdrantClient(":memory:")
        else:
            client = QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key or None)
        index = QdrantIndex(client=client, embedding=emb_cfg)

    gateway = RagInferenceAdapter(get_gateway())
    repo = SqlDocumentRepository()
    svc = RagService(gateway=gateway, store=index, repo=repo, config=cfg)
    if force_in_memory is None:
        _rag_service_singleton = svc
    return svc


def reset_rag_service() -> None:
    global _rag_service_singleton
    _rag_service_singleton = None


def _run_async(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # If already inside an event loop, run in a dedicated thread
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


class DocumentService:
    @staticmethod
    def upload_document(
        db: Session,
        user: User,
        *,
        filename: str,
        mime_type: str,
        data: bytes,
        title: str | None = None,
        doc_type: str = "syllabus",
        subject_id: uuid.UUID | None = None,
        institution_id: uuid.UUID | None = None,
    ) -> Document:
        if not has_role(user, RoleName.TEACHER, RoleName.INSTITUTION_ADMIN, RoleName.PLATFORM_ADMIN):
            raise PermissionDeniedError("Only teachers or admins can upload knowledge documents.")

        s = get_settings()
        if not data:
            raise AppError("Uploaded file is empty.")
        if len(data) > s.max_upload_bytes:
            raise AppError(f"File exceeds maximum size of {s.max_upload_bytes} bytes.")

        safe_name = Path(filename or "document.txt").name
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise AppError(f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}")

        if institution_id is None:
            inst_ids = _user_institution_ids(db, user)
            institution_id = inst_ids[0] if inst_ids else None

        sha = hashlib.sha256(data).hexdigest()
        doc = Document(
            owner_id=user.id,
            institution_id=institution_id,
            subject_id=subject_id,
            title=(title or safe_name)[:300],
            doc_type=doc_type,
            status="uploaded",
        )
        db.add(doc)
        db.flush()

        upload_root = Path(s.upload_dir) / str(doc.id)
        upload_root.mkdir(parents=True, exist_ok=True)
        dest = upload_root / f"v1_{sha[:12]}{ext}"
        dest.write_bytes(data)

        ver = DocumentVersion(
            document_id=doc.id,
            version_number=1,
            filename=safe_name[:300],
            mime_type=(mime_type or "application/octet-stream")[:100],
            size_bytes=len(data),
            sha256=sha,
            storage_uri=str(dest),
        )
        db.add(ver)
        db.flush()
        db.refresh(doc)
        return doc

    @staticmethod
    def list_documents(db: Session, user: User, *, subject_id: uuid.UUID | None = None) -> list[Document]:
        stmt = select(Document).options(selectinload(Document.versions)).order_by(Document.created_at.desc())
        if subject_id is not None:
            stmt = stmt.where(Document.subject_id == subject_id)
        if not has_role(user, RoleName.PLATFORM_ADMIN):
            inst_ids = _user_institution_ids(db, user)
            if inst_ids:
                stmt = stmt.where((Document.owner_id == user.id) | (Document.institution_id.in_(inst_ids)))
            else:
                stmt = stmt.where(Document.owner_id == user.id)
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_document(db: Session, user: User, document_id: uuid.UUID) -> Document:
        doc = db.scalar(
            select(Document).options(selectinload(Document.versions)).where(Document.id == document_id)
        )
        if not doc:
            raise NotFoundError("Document not found.")
        if has_role(user, RoleName.PLATFORM_ADMIN) or doc.owner_id == user.id:
            return doc
        inst_ids = _user_institution_ids(db, user)
        if doc.institution_id and doc.institution_id in inst_ids:
            return doc
        raise NotFoundError("Document not found.")

    @staticmethod
    def delete_document(db: Session, user: User, document_id: uuid.UUID) -> None:
        doc = DocumentService.get_document(db, user, document_id)
        if not has_role(user, RoleName.PLATFORM_ADMIN, RoleName.INSTITUTION_ADMIN) and doc.owner_id != user.id:
            raise PermissionDeniedError("Not authorized to delete this document.")
        tenant_id = resolve_tenant_id(doc.institution_id, doc.owner_id)
        rag = get_rag_service()
        try:
            _run_async(rag.delete_document(tenant_id, str(doc.id)))
        except Exception as exc:
            log.warning("rag_delete_failed", extra={"document_id": str(doc.id), "error": str(exc)})
        db.delete(doc)
        db.flush()

    @staticmethod
    def create_ingestion_job(db: Session, user: User, document_id: uuid.UUID, *, force: bool = False) -> IngestionJob:
        doc = DocumentService.get_document(db, user, document_id)
        if not has_role(user, RoleName.TEACHER, RoleName.INSTITUTION_ADMIN, RoleName.PLATFORM_ADMIN):
            raise PermissionDeniedError("Only teachers or admins can ingest documents.")
        latest = max(doc.versions, key=lambda v: v.version_number, default=None)
        if not latest:
            raise AppError("Document has no versions to ingest.")
        job = IngestionJob(
            document_version_id=latest.id,
            requested_by=user.id,
            status="pending",
            attempts=0,
            chunks_created=0,
        )
        db.add(job)
        db.flush()
        DocumentService.execute_ingestion_job(db, job, doc, latest, force=force)
        db.refresh(job)
        return job

    @staticmethod
    def execute_ingestion_job(
        db: Session,
        job: IngestionJob,
        doc: Document,
        ver: DocumentVersion,
        *,
        force: bool = False,
        rag: RagService | None = None,
    ) -> IngestionJob:
        job.status = "running"
        job.attempts += 1
        db.flush()

        path = Path(ver.storage_uri)
        if not path.exists():
            job.status = "failed"
            job.error = "Source file missing from storage."
            doc.status = "failed"
            db.flush()
            return job

        data = path.read_bytes()
        subject_name = None
        if doc.subject_id:
            subj = db.get(Subject, doc.subject_id)
            subject_name = subj.name if subj else None

        tenant_id = resolve_tenant_id(doc.institution_id, doc.owner_id)
        meta = DocumentMetadata(
            tenant_id=tenant_id,
            subject=subject_name,
            version=ver.version_number,
            extra={"doc_type": doc.doc_type},
        )
        svc = rag or get_rag_service()

        async def _run():
            await svc.setup()
            parsed = await svc.parse_document(data, ver.filename, str(doc.id))
            parents, children = svc.chunk_document(parsed, meta)
            if not children:
                return 0, None
            records = await svc.embed_chunks(children)
            await svc.index_document(parents, children, records, replace_older_versions=True)
            return children, None

        try:
            res_children, _ = _run_async(_run())
            if res_children == 0:
                job.status = "failed"
                job.error = "No chunks extracted from document."
                doc.status = "failed"
                db.flush()
                return job

            # Persist DocumentChunk rows in PostgreSQL (idempotent replace for version)
            existing_chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.version_id == ver.id)).all()
            for ec in existing_chunks:
                db.delete(ec)
            db.flush()

            for idx, c in enumerate(res_children):
                db.add(
                    DocumentChunk(
                        version_id=ver.id,
                        chunk_index=idx,
                        text=c.content,
                        token_count=c.token_count,
                        page_number=c.page_start,
                        vector_id=c.chunk_id,
                        meta={
                            "heading_path": c.heading_path,
                            "slide_number": c.slide_number,
                            "sheet_name": c.sheet_name,
                            "parent_id": c.parent_id,
                        },
                    )
                )
            job.chunks_created = len(res_children)
            job.status = "succeeded"
            job.error = None
            doc.status = "indexed"
            db.flush()
            return job
        except Exception as exc:
            log.exception("document_ingestion_failed", extra={"document_id": str(doc.id)})
            job.status = "failed"
            job.error = str(exc)[:1000]
            doc.status = "failed"
            db.flush()
            return job

    @staticmethod
    def get_ingestion_job(db: Session, user: User, job_id: uuid.UUID) -> IngestionJob:
        job = db.get(IngestionJob, job_id)
        if not job:
            raise NotFoundError("Ingestion job not found.")
        ver = db.get(DocumentVersion, job.document_version_id)
        if not ver:
            raise NotFoundError("Ingestion job not found.")
        DocumentService.get_document(db, user, ver.document_id)
        return job

    @staticmethod
    def query_knowledge(
        db: Session,
        user: User,
        *,
        query: str,
        subject: str | None = None,
        topic: str | None = None,
        document_ids: Sequence[uuid.UUID] | None = None,
        top_k: int = 8,
        mode: str = "hybrid",
    ) -> GroundedContext:
        inst_ids = _user_institution_ids(db, user)
        tenant_id = resolve_tenant_id(inst_ids[0] if inst_ids else None, user.id if not inst_ids else None)
        rag = get_rag_service()

        async def _q():
            await rag.setup()
            rq = RetrievalQuery(
                query_text=query,
                tenant_id=tenant_id,
                document_ids=[str(d) for d in document_ids] if document_ids else None,
                subject=subject,
                topic=topic,
                top_k=top_k,
                mode=mode,  # type: ignore[arg-type]
            )
            return await rag.retrieve_context(rq)

        return _run_async(_q())
