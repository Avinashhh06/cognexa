# Retrieval Guide

Pipeline (`Retriever.retrieve`): variants → per variant dense + sparse search (tenant filter always on) → RRF → near-dup removal → optional MMR → top_k.

Config (`RetrievalConfig`): `top_k=20, rrf_k=60, rerank_top_n=8, rerank_threshold=None, mmr_lambda=0.7, context_token_budget=3000, min_evidence_score=0.0, dedup_jaccard=0.85`.

Query preprocessing (`QueryPreprocessor`): NFKC/whitespace normalisation; optional heuristic decomposition on `?`/`;`/"and also" (`decompose_queries=True`); optional LLM `rewriter` callback (async, returns paraphrases); max 4 variants. `detect_script` returns a Unicode script, not a language.

Reranking: implement `Reranker.score(query, passages)`. `CrossEncoderReranker` wraps sentence-transformers (lazy import, downloads model on first use; **not exercised in these tests**). Cross-encoder scores are logits — calibrate `rerank_threshold` on real data. Without a reranker `retrieve_context` uses RRF scores, whose scale is ~0.01–0.03, so set thresholds accordingly.

Context assembly: best-first by rerank score → replace child with parent text → skip parents already used → drop near-duplicate parents → fit token budget (if the very best parent exceeds the budget, its child text is used) → `sufficient_evidence=False` with a reason if nothing qualifies.

Optional strategies HyDE / routing / multi-hop: not implemented; add only if EVALUATION_GUIDE results justify it.
