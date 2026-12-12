"""Retrieval evaluation runner: Recall@K, Precision@K, MRR, nDCG, latency. Reports unresolved examples explicitly."""
from __future__ import annotations

import statistics
import time
from typing import Any, Sequence

from ..models import ChildChunk, RetrievalQuery
from ..service import RagService
from .dataset import EvalExample, resolve_relevant_chunks
from .metrics import evaluate_run


async def run_retrieval_eval(svc: RagService, examples: Sequence[EvalExample], children: Sequence[ChildChunk], tenant_id: str,
                             k: int = 5, mode: str = "hybrid", use_mmr: bool = False) -> dict[str, Any]:
    runs, lat, unresolved = [], [], []
    for ex in examples:
        rel = resolve_relevant_chunks(ex, children)
        if not rel:
            unresolved.append(ex.question); continue
        t0 = time.perf_counter()
        hits = await svc.retrieve(RetrievalQuery(query_text=ex.question, tenant_id=tenant_id, top_k=k, mode=mode), use_mmr)  # type: ignore[arg-type]
        lat.append((time.perf_counter() - t0) * 1000)
        runs.append(([h.chunk.chunk_id for h in hits], rel))
    if not runs:
        raise ValueError("No evaluable examples: every example's evidence was unresolved")
    lat.sort()
    p95 = lat[min(len(lat) - 1, int(round(0.95 * (len(lat) - 1))))]
    return {"mode": mode + ("+mmr" if use_mmr else ""), "k": k, "n_evaluated": len(runs), "n_unresolved": len(unresolved),
            "unresolved_questions": unresolved, **evaluate_run(runs, k),
            "latency_ms_p50": statistics.median(lat), "latency_ms_p95": p95}
