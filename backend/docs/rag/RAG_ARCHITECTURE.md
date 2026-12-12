# COGNEXA RAG Architecture

Status: implemented and unit-tested against in-memory Qdrant with a fake gateway. NOT validated on real COGNEXA documents, real OpenAI embeddings, a real reranker or RAGAS-with-LLM.

```
bytes+filename → validate → parse (parsing/) → chunk (chunking/) → embed (embedding.py, via InferenceGateway)
 → index (store/qdrant_store.py: dense + sparse + parents) → [ingest status via DocumentRepository]
query → preprocess (retrieval/query.py) → dense + sparse per variant → RRF → dedup → (MMR)
 → rerank (retrieval/rerank.py) → parent expansion → token budget → GroundedContext (citations.py)
```
Facade: `app/rag/service.py::RagService`. Account 3 and Account 1 use only this + `models.py`.

## Decisions
- **Parent/child.** Children (≈350 tok default) are embedded and searched; parents (≈600–1200) are returned as evidence. Parents live in a payload-only Qdrant collection (`*_parents`) — PROPOSED; move to PostgreSQL behind another store if preferred.
- **Collection name = prefix + model + dimension.** Different models/dimensions cannot share a collection; changing model = new collection + reindex (explicit migration).
- **Deterministic IDs** (uuid5 of doc, version, kind, ordinal, content hash) → upsert is idempotent; same chunk, same point.
- **Versioning.** Changed content ⇒ version+1; new points are written first, then older versions deleted (old version stays searchable if the write fails; a failed new version is cleaned up).
- **Tenant isolation.** `tenant_id` is a required argument of every store call and of `RetrievalQuery`; `assemble_context` refuses chunks from another tenant.
- **Sparse.** Hashed term weights (1+ln tf), IDF applied by Qdrant; no vocabulary to maintain. Hash collisions possible (31-bit).
- **Fusion.** RRF(k=60) over every (variant × dense/sparse) list; then near-duplicate removal (Jaccard on word 3-shingles); optional MMR using stored dense vectors.
- **Embedding text** = heading path prefix + content (`metadata.context_prefix`). Stored content stays raw.
- **Citations never trusted from a model.** Built from retrieved chunks; validation checks chunk id, document, page/slide/sheet, heading and that the excerpt exists in the chunk or its parent. `resolve_answer_markers` maps `[n]` in an answer to real citations and returns unknown markers as invalid.

## Not implemented (deliberately or pending evidence)
Semantic chunking, HyDE, query routing, multi-hop, Docling parser, local HF embedding adapter, LLM query rewriting (a `Rewriter` hook exists; Account 3 supplies the LLM). None has evaluation evidence justifying the complexity yet.
