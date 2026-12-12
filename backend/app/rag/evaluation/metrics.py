"""Retrieval metrics (binary relevance). Pure functions; no invented numbers."""
from __future__ import annotations

import math
from typing import Hashable, Sequence


def recall_at_k(ranked: Sequence[Hashable], relevant: set, k: int) -> float:
    return len(set(ranked[:k]) & relevant) / len(relevant) if relevant else 0.0


def precision_at_k(ranked: Sequence[Hashable], relevant: set, k: int) -> float:
    top = ranked[:k]
    return sum(1 for x in top if x in relevant) / k if k > 0 else 0.0


def reciprocal_rank(ranked: Sequence[Hashable], relevant: set) -> float:
    for i, x in enumerate(ranked, 1):
        if x in relevant:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked: Sequence[Hashable], relevant: set, k: int) -> float:
    dcg = sum(1.0 / math.log2(i + 1) for i, x in enumerate(ranked[:k], 1) if x in relevant)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(relevant), k) + 1))
    return dcg / ideal if ideal else 0.0


def evaluate_run(runs: Sequence[tuple[Sequence[Hashable], set]], k: int) -> dict[str, float]:
    """Mean metrics over queries. runs = [(ranked_ids, relevant_ids), ...]."""
    if not runs:
        raise ValueError("no queries to evaluate")
    n = len(runs)
    return {f"recall@{k}": sum(recall_at_k(r, rel, k) for r, rel in runs) / n,
            f"precision@{k}": sum(precision_at_k(r, rel, k) for r, rel in runs) / n,
            "mrr": sum(reciprocal_rank(r, rel) for r, rel in runs) / n,
            f"ndcg@{k}": sum(ndcg_at_k(r, rel, k) for r, rel in runs) / n}
