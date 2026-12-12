"""RagService: the facade Account 1 (document APIs) and Account 3 (agents) call. Hides Qdrant details.

Method names follow docs/rag/RAG_SERVICE_CONTRACT.md. All I/O methods are async; CPU-bound parsing runs in threads.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Sequence

from .chunking import chunk_document as _chunk
from .citations import assemble_context as _assemble
from .citations import validate_citations as _validate
from .config import RagConfig
from .embedding import EmbeddingCache, EmbeddingEngine, embed_text_for
from .errors import RagError
from .interfaces import DocumentRepository, InferenceGateway
from .models import (ChildChunk, Citation, CitationValidation, DocumentMetadata, EmbeddingRecord, GroundedContext,
                     IngestionResult, ParentChunk, ParsedDocument, RerankedResult, RetrievalQuery, RetrievedChunk)
from .parsing import parse_document as _parse
from .retrieval.pipeline import Retriever
from .retrieval.query import QueryPreprocessor
from .retrieval.rerank import Reranker
from .retrieval.rerank import rerank as _rerank
from .sparse import SparseEncoder
from .store import QdrantIndex
from .tokens import TokenCounter, count_tokens

log = logging.getLogger("cognexa.rag.service")


class InMemoryDocumentRepository:
    """Dev/test ONLY. Production uses Account 1's PostgreSQL-backed DocumentRepository."""

    def __init__(self) -> None:
        self._d: dict[tuple[str, str], IngestionResult] = {}

    async def get_ingestion_status(self, document_id: str, tenant_id: str) -> IngestionResult | None:
        return self._d.get((tenant_id, document_id))

    async def save_ingestion_status(self, tenant_id: str, result: IngestionResult) -> None:
        self._d[(tenant_id, result.document_id)] = result


class RagService:
    def __init__(self, gateway: InferenceGateway, store: QdrantIndex, repo: DocumentRepository | None = None,
                 reranker: Reranker | None = None, config: RagConfig | None = None, cache: EmbeddingCache | None = None,
                 preprocessor: QueryPreprocessor | None = None, token_counter: TokenCounter = count_tokens) -> None:
        self.cfg = config or RagConfig()
        self.store, self.repo, self.reranker, self.tc = store, repo or InMemoryDocumentRepository(), reranker, token_counter
        self.sparse = SparseEncoder()
        self.engine = EmbeddingEngine(gateway, self.cfg.embedding, cache, token_counter)
        self.retriever = Retriever(store, self.engine, self.sparse, self.cfg.retrieval, preprocessor)

    async def setup(self) -> None:
        await asyncio.to_thread(self.store.ensure_collection)

    async def health(self) -> dict:
        return await asyncio.to_thread(self.store.health)

    # ---------- ingestion stages (each usable on its own) ----------
    async def parse_document(self, data: bytes, filename: str, document_id: str | None = None) -> ParsedDocument:
        return await asyncio.to_thread(_parse, data, filename, document_id, self.cfg.parsing)

    def chunk_document(self, parsed: ParsedDocument, metadata: DocumentMetadata) -> tuple[list[ParentChunk], list[ChildChunk]]:
        return _chunk(parsed, metadata, self.cfg.chunking, self.tc)

    async def embed_chunks(self, children: Sequence[ChildChunk]) -> list[EmbeddingRecord]:
        return await self.engine.embed_chunks(children)

    async def index_document(self, parents: Sequence[ParentChunk], children: Sequence[ChildChunk],
                             records: Sequence[EmbeddingRecord], replace_older_versions: bool = True) -> None:
        if not children:
            raise RagError("Nothing to index: no chunks")
        sp = [self.sparse.encode_document(embed_text_for(c)) for c in children]
        await asyncio.to_thread(self.store.upsert_parents, parents)
        await asyncio.to_thread(self.store.upsert_children, children, records, sp)
        if replace_older_versions:  # after upsert: old version stays searchable if the new write fails
            c0 = children[0]
            await asyncio.to_thread(self.store.delete_document, c0.tenant_id, c0.document_id, c0.version)

    async def ingest_document(self, data: bytes, filename: str, metadata: DocumentMetadata,
                              document_id: str | None = None, force: bool = False) -> IngestionResult:
        """Full pipeline. Idempotent: same content_hash already indexed -> returns existing result (unless force).
        Changed content -> version+1, new vectors written, stale version removed. Failures are RECORDED, not lost."""
        tenant = metadata.tenant_id
        doc_id, version, started_version, prior = document_id, metadata.version, None, None
        warnings: list = []

        async def save(status: str, **kw) -> IngestionResult:
            r = IngestionResult(document_id=doc_id or "unknown", status=status, version=version, warnings=warnings, **kw)  # type: ignore[arg-type]
            if doc_id:
                await self.repo.save_ingestion_status(tenant, r)
            return r

        try:
            parsed = await self.parse_document(data, filename, document_id)
            doc_id, warnings = parsed.document_id, list(parsed.extraction_warnings)
            digest = parsed.metadata["content_hash"]
            prior = await self.repo.get_ingestion_status(doc_id, tenant)
            if prior and prior.status == "indexed" and prior.content_hash == digest and not force:
                log.info("ingest skipped (unchanged) doc=%s", doc_id)
                return prior
            version = max(metadata.version, prior.version + 1) if prior and prior.content_hash != digest else (prior.version if prior else metadata.version)
            meta = metadata.model_copy(update={"version": version, "content_hash": digest})
            await save("parsed", content_hash=digest)
            parents, children = self.chunk_document(parsed, meta)
            if not children:
                raise RagError(f"'{filename}' produced no indexable chunks")
            await save("chunked", content_hash=digest, parent_count=len(parents), child_count=len(children))
            records = await self.embed_chunks(children)
            await save("embedded", content_hash=digest, parent_count=len(parents), child_count=len(children))
            started_version = version
            await self.index_document(parents, children, records)
            return await save("indexed", content_hash=digest, parent_count=len(parents), child_count=len(children))
        except Exception as e:
            log.exception("ingest failed doc=%s", doc_id)
            if started_version is not None and doc_id and (prior is None or prior.version != started_version):
                try:  # drop half-written NEW version; previous version (if any) remains
                    await asyncio.to_thread(self.store.delete_document, tenant, doc_id, None, started_version)
                except Exception:
                    log.exception("cleanup of partial index failed doc=%s", doc_id)
            return await save("failed", error=f"{type(e).__name__}: {e}")

    async def get_ingestion_status(self, document_id: str, tenant_id: str) -> IngestionResult | None:
        return await self.repo.get_ingestion_status(document_id, tenant_id)

    async def delete_document(self, tenant_id: str, document_id: str) -> None:
        await asyncio.to_thread(self.store.delete_document, tenant_id, document_id)

    # ---------- retrieval ----------
    async def retrieve(self, query: RetrievalQuery, use_mmr: bool = False) -> list[RetrievedChunk]:
        return await self.retriever.retrieve(query, use_mmr)

    async def retrieve_hybrid(self, query: RetrievalQuery, use_mmr: bool = False) -> list[RetrievedChunk]:
        return await self.retriever.retrieve(query.model_copy(update={"mode": "hybrid"}), use_mmr)

    async def rerank(self, query_text: str, retrieved: Sequence[RetrievedChunk]) -> list[RerankedResult]:
        if self.reranker is None:
            raise RagError("No reranker configured")
        r = self.cfg.retrieval
        return await _rerank(query_text, retrieved, self.reranker, r.rerank_top_n, r.rerank_threshold)

    async def assemble_context(self, query: str, tenant_id: str, results: Sequence[RerankedResult]) -> GroundedContext:
        ids = [r.retrieved.chunk.parent_id for r in results]
        parents = await asyncio.to_thread(self.store.get_parents, ids, tenant_id) if ids else {}
        return _assemble(query, tenant_id, results, parents, self.cfg.retrieval, self.tc)

    async def validate_citations(self, citations: Sequence[Citation], retrieved: Sequence[ChildChunk], tenant_id: str) -> list[CitationValidation]:
        parents = await asyncio.to_thread(self.store.get_parents, [c.parent_id for c in retrieved], tenant_id) if retrieved else {}
        return _validate(citations, retrieved, parents)

    async def retrieve_context(self, query: RetrievalQuery, use_mmr: bool = False) -> GroundedContext:
        """One call for Account 3: retrieve -> rerank (if configured) -> parent-expand -> budget -> GroundedContext.
        Without a reranker, retrieval scores (RRF) stand in as rerank_score, so rerank_threshold is on RRF scale."""
        hits = await self.retrieve(query, use_mmr)
        if self.reranker is not None:
            results = await self.rerank(query.query_text, hits)
        else:
            results = [RerankedResult(retrieved=h, rerank_score=h.score) for h in hits[: self.cfg.retrieval.rerank_top_n]]
        return await self.assemble_context(query.query_text, query.tenant_id, results)
