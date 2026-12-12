"""Hybrid retriever: (multi-query) x (dense, sparse) -> RRF -> dedup -> optional MMR. Tenant filter is mandatory."""
from __future__ import annotations

import asyncio
import logging
import time

from ..config import RetrievalConfig
from ..embedding import EmbeddingEngine
from ..models import ChildChunk, RetrievalQuery, RetrievedChunk
from ..sparse import SparseEncoder
from ..store import QdrantIndex
from .fusion import dedup, mmr, reciprocal_rank_fusion
from .query import QueryPreprocessor

log = logging.getLogger("cognexa.rag.retrieval")


class Retriever:
    def __init__(self, store: QdrantIndex, engine: EmbeddingEngine, sparse: SparseEncoder | None = None,
                 config: RetrievalConfig | None = None, preprocessor: QueryPreprocessor | None = None) -> None:
        self.store, self.engine = store, engine
        self.sparse = sparse or SparseEncoder()
        self.cfg = config or RetrievalConfig()
        self.pre = preprocessor or QueryPreprocessor()

    async def retrieve(self, q: RetrievalQuery, use_mmr: bool = False) -> list[RetrievedChunk]:
        t0 = time.perf_counter()
        variants = await self.pre.variants(q.query_text)
        flt = dict(document_ids=q.document_ids, subject=q.subject, topic=q.topic)
        pool = max(q.top_k * 2, q.top_k)  # candidates per list
        chunks: dict[str, ChildChunk] = {}
        raw: dict[str, float] = {}
        lists: list[list[str]] = []
        qvecs: list[list[float]] = []
        if q.mode in ("dense", "hybrid"):
            qvecs = await self.engine.embed_texts(variants)
            for vec in qvecs:
                hits = await asyncio.to_thread(self.store.search_dense, vec, q.tenant_id, pool, **flt)
                lists.append([c.chunk_id for c, _ in hits])
                for c, s in hits:
                    chunks[c.chunk_id] = c; raw[c.chunk_id] = max(raw.get(c.chunk_id, s), s)
        if q.mode in ("sparse", "hybrid"):
            for v in variants:
                idx, val = self.sparse.encode_query(v)
                hits = await asyncio.to_thread(self.store.search_sparse, idx, val, q.tenant_id, pool, **flt)
                lists.append([c.chunk_id for c, _ in hits])
                for c, s in hits:
                    chunks[c.chunk_id] = c
                    if q.mode == "sparse":
                        raw[c.chunk_id] = max(raw.get(c.chunk_id, s), s)
        if q.mode == "hybrid" or len(lists) > 1:
            fused = reciprocal_rank_fusion(lists, k=self.cfg.rrf_k)
            ranked, score, source = [i for i, _ in fused], dict(fused), "fused"
        else:
            ranked, score, source = lists[0] if lists else [], raw, q.mode
        keep = dedup([(i, chunks[i].content) for i in ranked], self.cfg.dedup_jaccard)
        if use_mmr and qvecs and len(keep) > 1:
            cand = keep[: q.top_k * 2]
            vecs = await asyncio.to_thread(self.store.fetch_dense, cand, q.tenant_id)
            cand = [i for i in cand if i in vecs]
            sel = mmr(qvecs[0], [vecs[i] for i in cand], q.top_k, self.cfg.mmr_lambda)
            keep = [cand[i] for i in sel]
        out = [RetrievedChunk(chunk=chunks[i], score=float(score[i]), retrieval_source=source) for i in keep[: q.top_k]]  # type: ignore[arg-type]
        log.info("retrieve tenant=%s mode=%s variants=%d hits=%d ms=%.1f", q.tenant_id, q.mode, len(variants), len(out), (time.perf_counter() - t0) * 1000)
        return out
