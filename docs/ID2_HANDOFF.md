# ID2 HANDOFF — COGNEXA RAG (Account 2)

**Read first:** Account 1's INTEGRATION_CONTRACT / DATABASE_SCHEMA / API_SPECIFICATION / ID1_HANDOFF were NOT available. Every assumption about Account 1 is in `backend/app/rag/interfaces.py` (PROPOSED). Align before wiring.

## 1. Implemented
Parsers (8 formats), structure-aware parent/child chunking, embedding engine, Qdrant store (dense+sparse, tenant-mandatory, versioned, idempotent), hybrid retrieval with RRF/dedup/MMR, reranker interface + cross-encoder adapter, query preprocessing, citation build/validate, grounded context + no-answer, `RagService` facade, retrieval metrics + runner, RAGAS adapter, synthetic dataset + benchmark script.
## 2. Files
`backend/app/rag/{models,config,errors,tokens,interfaces,sparse,embedding,citations,service}.py`, `parsing/`, `chunking/`, `retrieval/`, `store/`, `evaluation/`; tests `backend/tests/rag/`; scripts + data `backend/scripts/rag/`; docs `backend/docs/rag/` and this file; `backend/requirements-rag.txt`; `docs/ID2_PROGRESS.md`.
## 3. Interfaces
`docs`: `backend/docs/rag/RAG_SERVICE_CONTRACT.md`.
## 4. Dependencies
`backend/requirements-rag.txt` (versions are what the sandbox installed; reconcile with Account 1's lockfile). Optional, untested: sentence-transformers, Tesseract/pytesseract.
## 5. Environment variables
`app/rag` reads none. Account 1 maps its settings to `RagConfig` (embedding model/dimension, chunk sizes, retrieval) and builds `QdrantClient(url, api_key)`. Test-only: `COGNEXA_QDRANT_URL`, `COGNEXA_QDRANT_API_KEY` enable the real-Qdrant integration test.
## 6. Qdrant
Collections `cognexa_<model>_<dim>` (named vectors `dense` cosine size=dim, `sparse` IDF) and `…_parents` (1-dim dummy vector, payload only). Point id = chunk uuid. Payload indexes: tenant_id, document_id, subject, topic, content_type (keyword), version (integer). Changing model/dimension ⇒ new collection + reindex.
## 7. Account 1 integration
Upload API: validate auth/tenant → `svc.ingest_document(bytes, filename, DocumentMetadata(tenant_id=…, subject=…, topic=…), document_id=<postgres id>)` in a background task; persist `IngestionResult` through your `DocumentRepository` (implement `get_ingestion_status/save_ingestion_status`; the in-memory repo is dev-only). Status endpoint → `get_ingestion_status`. Delete endpoint → `delete_document` (after/with the Postgres delete). Provide `InferenceGateway.embed(texts, model=…)` returning vectors, model name, prompt token count. Postgres stays source of truth; Qdrant is rebuildable by re-ingesting.
## 8. Account 3
`ctx = await svc.retrieve_context(RetrievalQuery(query_text, tenant_id, …))`; if `not ctx.sufficient_evidence` → say it can't answer; else prompt with `format_evidence_prompt(ctx)`; verify with `resolve_answer_markers`; send `ctx.citations` to the frontend.
## 9. Tests (actual)
`cd backend && python -m pytest tests/rag -q` → **82 passed, 1 skipped** (skipped = real-Qdrant integration test, needs `COGNEXA_QDRANT_URL`). Sandbox: Python 3.12.3, qdrant-client 1.20.0 local in-memory mode. Not run: real Qdrant server, OpenAI, cross-encoder model, Tesseract OCR, RAGAS with an LLM.
Benchmark: see EVALUATION_GUIDE (synthetic, not meaningful for quality).
## 10. Known limitations
- Account 1 interfaces unverified. Parent storage in Qdrant is a proposal.
- Qdrant local mode ignores payload indexes and does not prove server-side performance or filtering at scale.
- Token counting approximate; chunk defaults untuned; no real-document evaluation; RAGAS never executed.
- No Docling, no OCR validation, no semantic chunking, HyDE, routing, multi-hop, LLM rewriting (hook only).
- XLSX merged cells undetected; DOCX headers/footers/footnotes ignored; PDF heading detection heuristic; large CSVs loaded fully.
- Hashed sparse vocabulary can collide (31-bit).
- `ingest_document` uses read-then-write status checks; concurrent ingests of the same document are not locked (Account 1 should serialise per document id).
- No automatic prompt-injection defence for ingested text: evidence is data; Account 3's prompt must treat it as untrusted.
