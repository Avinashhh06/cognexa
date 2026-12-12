# RAG Service Contract (`app.rag.service.RagService`)

Construct: `RagService(gateway: InferenceGateway, store: QdrantIndex, repo: DocumentRepository|None, reranker: Reranker|None, config: RagConfig|None, cache=None, preprocessor=None, token_counter=count_tokens)`; then `await svc.setup()` once (creates/validates collections).
`InferenceGateway` and `DocumentRepository` are **PROPOSED** protocols in `interfaces.py` (Account 1 real contracts were unavailable).

| Method | Signature | Notes |
|---|---|---|
| `ingest_document` | `async (data: bytes, filename: str, metadata: DocumentMetadata, document_id: str\|None=None, force=False) -> IngestionResult` | Full pipeline. Never raises for document problems: returns `status="failed"` + `error` (also saved via repo). Same content_hash already indexed → returns existing result (idempotent). |
| `parse_document` | `async (data, filename, document_id=None) -> ParsedDocument` | Raises `ValidationError_`, `UnsupportedFormatError`, `ParsingError`. Warnings in `extraction_warnings`. |
| `chunk_document` | `(parsed, metadata) -> (list[ParentChunk], list[ChildChunk])` | Sync, deterministic. |
| `embed_chunks` | `async (children) -> list[EmbeddingRecord]` | Retry/backoff; raises `EmbeddingError` / `EmbeddingDimensionError`. |
| `index_document` | `async (parents, children, records, replace_older_versions=True) -> None` | Upsert then drop stale versions. |
| `delete_document` | `async (tenant_id, document_id) -> None` | Children + parents; no-op if absent. |
| `get_ingestion_status` | `async (document_id, tenant_id) -> IngestionResult\|None` | Delegates to repo. |
| `retrieve` | `async (query: RetrievalQuery, use_mmr=False) -> list[RetrievedChunk]` | `query.mode` ∈ dense/sparse/hybrid. |
| `retrieve_hybrid` | same | Forces hybrid. |
| `rerank` | `async (query_text, retrieved) -> list[RerankedResult]` | Raises `RagError` if no reranker configured. |
| `assemble_context` | `async (query, tenant_id, results) -> GroundedContext` | Parent expansion, dedup, token budget, no-answer. |
| `validate_citations` | `async (citations, retrieved_chunks, tenant_id) -> list[CitationValidation]` | |
| `retrieve_context` | `async (query, use_mmr=False) -> GroundedContext` | **Recommended single call for Account 3.** Without a reranker, RRF scores act as rerank scores. |
| `health` | `async () -> dict` | `{ok, collection, points, status}` or `{ok: False, error}`. |

Helpers (pure): `citations.format_evidence_prompt(ctx)`, `citations.resolve_answer_markers(answer, ctx) -> (valid_citations, invalid_markers)`.

## Key models (`app/rag/models.py`)
`RetrievalQuery(query_text, tenant_id [required], document_ids?, subject?, topic?, top_k=20, mode="hybrid")`
`GroundedContext(query, tenant_id, passages[ContextPassage], citations[Citation], sufficient_evidence, no_answer_reason?, total_tokens)`
`Citation(source_name, document_id, chunk_id, excerpt, page_number?, slide_number?, sheet_name?, section_heading?)`
`IngestionResult(document_id, status ∈ pending/parsed/chunked/embedded/indexed/failed, version, content_hash, parent_count, child_count, warnings, error?, updated_at)`

## Behavioural guarantees (tested)
Tenant isolation on all modes; no-answer (`sufficient_evidence=False`) when nothing passes thresholds; citation forgery rejected; delete/update leave no stale vectors; ingest idempotent; failed embed keeps previous version searchable.
Account 3 must: check `sufficient_evidence` before generating; put `format_evidence_prompt(ctx)` in the prompt; run `resolve_answer_markers` on the answer and drop/flag invalid markers; return `ctx.citations` to the frontend.
