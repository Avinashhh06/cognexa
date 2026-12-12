"""Topic progress tracking from COGNEXA assessment evidence ONLY (never from engagement/absence)."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime

from .schemas import DataOrigin, MasteryEvidence, TopicProgress
from .engine import load_policy


def _slope(ys: list[float]) -> float:
    n = len(ys); xm = (n - 1) / 2; ym = sum(ys) / n
    den = sum((i - xm) ** 2 for i in range(n))
    return sum((i - xm) * (y - ym) for i, y in enumerate(ys)) / den


def track_progress(learner_id: str, evidence: list[MasteryEvidence], now: datetime | None = None, policy: dict | None = None) -> list[TopicProgress]:
    """Recency-weighted mean of score fractions per topic. Evidence for other learners is rejected, not skipped silently."""
    policy = policy or load_policy(); mp = policy["mastery"]
    foreign = [e for e in evidence if e.learner_id != learner_id]
    if foreign:
        raise ValueError("evidence belongs to a different learner (cross-learner leakage guard)")
    by_topic: dict[str, list[MasteryEvidence]] = defaultdict(list)
    for e in evidence:
        if e.origin == DataOrigin.REFERENCE_DATASET:
            raise ValueError("reference dataset rows are not topic assessment evidence")
        by_topic[e.topic_id].append(e)
    out = []
    for topic, evs in sorted(by_topic.items()):
        evs.sort(key=lambda e: e.assessed_at); n = len(evs)
        ref_t = now or evs[-1].assessed_at
        lam = math.log(2) / mp["recency_half_life_days"]
        ws = [math.exp(-lam * max((ref_t - e.assessed_at).total_seconds() / 86400, 0)) for e in evs]
        est = sum(w * e.score_fraction for w, e in zip(ws, evs)) / sum(ws)
        status = ("established" if n >= mp["min_attempts_established"] else "developing" if n >= mp["min_attempts_developing"]
                  else "emerging" if n == 2 else "insufficient_evidence")
        trend = "unknown"
        if n >= mp["trend_min_attempts"]:
            sl = _slope([e.score_fraction for e in evs])
            trend = "improving" if sl > mp["trend_slope_abs"] else "declining" if sl < -mp["trend_slope_abs"] else "stable"
        out.append(TopicProgress(topic_id=topic, attempts=n, mastery_estimate=round(est, 4) if n >= 1 else None, status=status,
                                 trend=trend, evidence_count_required=mp["min_attempts_developing"]))
    return out
