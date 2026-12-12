"""Pure ranking algorithms: RRF, dedup, MMR. No I/O, fully unit-testable."""
from __future__ import annotations

import re
from typing import Hashable, Sequence, TypeVar

import numpy as np

K = TypeVar("K", bound=Hashable)


def reciprocal_rank_fusion(rankings: Sequence[Sequence[K]], k: int = 60,
                           weights: Sequence[float] | None = None) -> list[tuple[K, float]]:
    """score(d) = sum_i w_i / (k + rank_i(d)), rank is 1-based. Ties keep first-seen order."""
    if weights is not None and len(weights) != len(rankings):
        raise ValueError("weights length must match rankings")
    scores: dict[K, float] = {}
    order: dict[K, int] = {}
    for li, ranking in enumerate(rankings):
        w = 1.0 if weights is None else weights[li]
        seen: set[K] = set()
        for rank, item in enumerate(ranking, 1):
            if item in seen:
                continue  # a list contributes once per item
            seen.add(item)
            scores[item] = scores.get(item, 0.0) + w / (k + rank)
            order.setdefault(item, len(order))
    return sorted(scores.items(), key=lambda kv: (-kv[1], order[kv[0]]))


_W = re.compile(r"\w+", re.UNICODE)


def _shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    w = [x.lower() for x in _W.findall(text)]
    return {tuple(w[i:i + n]) for i in range(max(1, len(w) - n + 1))}


def jaccard(a: str, b: str) -> float:
    sa, sb = _shingles(a), _shingles(b)
    return len(sa & sb) / len(sa | sb) if (sa or sb) else 1.0


def dedup(items: Sequence[tuple[K, str]], threshold: float = 0.85) -> list[K]:
    """Keep first of near-duplicate texts (Jaccard over word 3-shingles >= threshold). Order-preserving."""
    kept: list[tuple[K, str]] = []
    for key, text in items:
        if not any(jaccard(text, t) >= threshold for _, t in kept):
            kept.append((key, text))
    return [k for k, _ in kept]


def _unit(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=-1, keepdims=True)
    return m / np.where(n == 0, 1, n)


def mmr(query_vec: Sequence[float], cand_vecs: Sequence[Sequence[float]], k: int, lambda_: float = 0.7) -> list[int]:
    """Maximal Marginal Relevance. Returns candidate indices in selection order.
    score = lambda*sim(q,d) - (1-lambda)*max sim(d, selected)."""
    if not 0 <= lambda_ <= 1:
        raise ValueError("lambda_ must be in [0,1]")
    if not len(cand_vecs):
        return []
    C = _unit(np.asarray(cand_vecs, dtype=float))
    q = _unit(np.asarray(query_vec, dtype=float))
    rel = C @ q
    sel: list[int] = []
    rest = list(range(len(C)))
    while rest and len(sel) < k:
        if sel:
            red = (C[rest] @ C[sel].T).max(axis=1)
            sc = lambda_ * rel[rest] - (1 - lambda_) * red
        else:
            sc = rel[rest]
        best = rest[int(np.argmax(sc))]
        sel.append(best); rest.remove(best)
    return sel
