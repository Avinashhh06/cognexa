"""Reranking. Reranker is a Protocol so tests/other providers plug in; CrossEncoderReranker needs sentence-transformers."""
from __future__ import annotations

import asyncio
from typing import Protocol, Sequence

from ..models import RerankedResult, RetrievedChunk


class Reranker(Protocol):
    async def score(self, query: str, passages: Sequence[str]) -> list[float]: ...


class CrossEncoderReranker:
    """Hugging Face cross-encoder (lazy import; model downloads on first use). Scores are raw logits, NOT probabilities:
    calibrate `rerank_threshold` on real data before relying on it."""

    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2", max_length: int = 512) -> None:
        self.model_name, self.max_length, self._model = model_name, max_length, None

    def _load(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder
            self._model = CrossEncoder(self.model_name, max_length=self.max_length)
        return self._model

    async def score(self, query: str, passages: Sequence[str]) -> list[float]:
        def run() -> list[float]:
            return [float(s) for s in self._load().predict([(query, p) for p in passages])]
        return await asyncio.to_thread(run)


async def rerank(query: str, retrieved: Sequence[RetrievedChunk], reranker: Reranker, top_n: int | None = None,
                 threshold: float | None = None) -> list[RerankedResult]:
    if not retrieved:
        return []
    scores = await reranker.score(query, [r.chunk.content for r in retrieved])
    if len(scores) != len(retrieved):
        raise ValueError(f"Reranker returned {len(scores)} scores for {len(retrieved)} passages")
    out = [RerankedResult(retrieved=r, rerank_score=s) for r, s in zip(retrieved, scores)]
    out.sort(key=lambda x: -x.rerank_score)  # stable: ties keep retrieval order
    if threshold is not None:
        out = [x for x in out if x.rerank_score >= threshold]
    return out[:top_n] if top_n else out
