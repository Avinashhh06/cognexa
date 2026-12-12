"""Deterministic, explainable adaptive-learning engine.

No LLM and no randomness here. Same input + same policy => same output. Thresholds live in config/policy.yaml.
Engagement/absence are used for *support intensity and risk flags*. Topic difficulty is chosen ONLY from COGNEXA
assessment evidence (see mastery.py); without it the engine requests a diagnostic instead of guessing.
"""
from __future__ import annotations

import operator
import os
from functools import lru_cache
from pathlib import Path

import yaml

from .dataset import ENGAGEMENT_COLS
from .reference import ReferenceCohort, load_reference
from .schemas import (AdaptiveReport, DataOrigin, DifficultyPlan, EngagementProfile, IndicatorProfile, LearnerSnapshot,
                      ModelEstimate, PacePlan, Provenance, Recommendation, RiskAssessment, RiskFlag, TopicProgress)

CONFIG_DIR = Path(__file__).parent / "config"
_OPS = {"lt": operator.lt, "le": operator.le, "gt": operator.gt, "ge": operator.ge, "eq": operator.eq,
        "in": lambda a, b: a in b}

LIMITATIONS = [
    "Engagement and absence indicate study behaviour, not mastery of individual curriculum topics.",
    "Reference cohort is a single-school xAPI snapshot (n=478, one term); percentiles are contextual, not norms.",
    "Model estimates describe the overall performance band, are cross-sectional, and are not individual predictions.",
    "Topic mastery appears only when COGNEXA assessment evidence exists.",
]


class SyntheticInProductionError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def load_policy() -> dict:
    return yaml.safe_load((CONFIG_DIR / "policy.yaml").read_text())


@lru_cache(maxsize=1)
def load_rules() -> list[dict]:
    return yaml.safe_load((CONFIG_DIR / "recommendation_rules.yaml").read_text())["rules"]


def guard_origin(snapshot: LearnerSnapshot) -> None:
    if snapshot.origin == DataOrigin.SYNTHETIC_DEMO and os.getenv("COGNEXA_ENV", "development") == "production":
        raise SyntheticInProductionError("synthetic demo learner rejected in production")


# ---------------------------------------------------------------- engagement
def profile_engagement(s: LearnerSnapshot, ref: ReferenceCohort | None = None, policy: dict | None = None) -> EngagementProfile:
    ref, policy = ref or load_reference(), policy or load_policy()
    present = {c: getattr(s, c) for c in ENGAGEMENT_COLS if getattr(s, c) is not None}
    if not present:
        return EngagementProfile(complete=False, reference_cohort=ref.name)
    inds = [IndicatorProfile(name=c, value=v, percentile=ref.percentile(c, v)) for c, v in present.items()]
    w = policy["engagement"]["weights"]
    comp = sum(i.percentile * w[i.name] for i in inds) / sum(w[i.name] for i in inds)
    cut = policy["engagement"]["level_cutoffs"]
    level = "low" if comp < cut["low_below"] else "high" if comp >= cut["high_from"] else "moderate"
    pat = "unknown"
    if len(inds) == len(ENGAGEMENT_COLS):
        p = {i.name: i.percentile for i in inds}
        hi, lo = policy["engagement"]["pattern"]["high_pct"], policy["engagement"]["pattern"]["low_pct"]
        active = (p["raised_hands"] + p["discussion_participation"]) / 2
        if all(v <= lo for v in p.values()):
            pat = "low_all"
        elif p["visited_resources"] >= hi and active <= lo:
            pat = "passive_consumer"
        elif p["announcements_viewed"] <= lo and p["visited_resources"] >= hi:
            pat = "communication_gap"
        else:
            pat = "balanced"
    return EngagementProfile(complete=len(inds) == len(ENGAGEMENT_COLS), indicators=inds, composite_percentile=round(comp, 2),
                             level=level, pattern=pat, reference_cohort=ref.name)


# ---------------------------------------------------------------- risk
def assess_risk(s: LearnerSnapshot, eng: EngagementProfile, estimate: ModelEstimate | None = None, policy: dict | None = None) -> RiskAssessment:
    policy = policy or load_policy()
    rp = policy["risk"]; w = rp["weights"]
    pct = {i.name: i.percentile for i in eng.indicators}
    flags: list[RiskFlag] = []
    evaluable = 0.0  # weight mass we could actually check
    def add(code, fired, evidence, avail=True):
        nonlocal evaluable
        if avail:
            evaluable += w[code]
        if avail and fired:
            flags.append(RiskFlag(code=code, weight=w[code], evidence=evidence))
    add("absence_above_7", s.absence_band == "Above-7", "absence_band = Above-7", s.absence_band is not None)
    add("low_engagement_composite", (eng.composite_percentile or 100) <= rp["low_composite_pct"] and eng.complete,
        f"composite engagement percentile {eng.composite_percentile}", eng.complete)
    lo = rp["low_indicator_pct"]
    add("low_resource_visits", pct.get("visited_resources", 100) <= lo, f"visited_resources percentile {pct.get('visited_resources')}", "visited_resources" in pct)
    add("low_participation", ((pct.get("raised_hands", 100) + pct.get("discussion_participation", 100)) / 2) <= lo and
        {"raised_hands", "discussion_participation"} <= pct.keys(), "raised_hands/discussion_participation percentiles low",
        {"raised_hands", "discussion_participation"} <= pct.keys())
    add("low_announcement_views", pct.get("announcements_viewed", 100) <= lo, f"announcements_viewed percentile {pct.get('announcements_viewed')}", "announcements_viewed" in pct)
    notes: list[str] = []
    if evaluable < 0.5 * sum(w.values()):
        return RiskAssessment(level="unknown", score=None, flags=flags, model_estimate=estimate,
                              notes=["Too little observed data to assess risk; collect engagement data first."])
    score = round(sum(f.weight for f in flags) / evaluable, 4)
    cut = rp["level_cutoffs"]
    level = "high" if score >= cut["high_from"] else "elevated" if score >= cut["elevated_from"] else "low"
    if evaluable < sum(w.values()):
        notes.append("Score normalised over the indicators that were available.")
    if estimate and estimate.band_probabilities["L"] >= rp["model_high_risk_prob_L"]:
        notes.append(f"Band model gives P(low band)={estimate.band_probabilities['L']:.2f} (informational; does not alter rule score).")
    return RiskAssessment(level=level, score=score, flags=flags, model_estimate=estimate, notes=notes)


# ---------------------------------------------------------------- pace / difficulty
def plan_pace(eng: EngagementProfile, risk: RiskAssessment, progress: list[TopicProgress], policy: dict | None = None) -> PacePlan:
    policy = policy or load_policy(); pp = policy["pace"]
    if risk.level == "unknown":
        return PacePlan(pace="unknown", content_volume_multiplier=pp["standard"]["multiplier"], suggested_sessions_per_week=None,
                        rationale=["Insufficient data: using standard volume until evidence is collected."])
    req = pp["accelerate_requires"]
    ev = [p for p in progress if p.mastery_estimate is not None and p.status in ("developing", "established")]
    best = max((p.mastery_estimate for p in ev), default=None)
    why: list[str] = []
    if risk.level == "high":
        key = "supported"; why.append(f"risk level high (score {risk.score})")
    elif (risk.level == "low" and (eng.composite_percentile or 0) >= req["composite_pct_min"]
          and best is not None and best >= req["topic_mastery_min"] and len(ev) >= 1):
        key = "accelerated"; why.append(f"low risk, engagement percentile {eng.composite_percentile}, assessed mastery {best:.2f}")
    elif risk.level == "elevated":
        key = "supported"; why.append(f"risk level elevated (score {risk.score})")
    else:
        key = "standard"; why.append("no risk or mastery evidence warranting a change")
    if key != "accelerated" and risk.level == "low" and best is None and (eng.composite_percentile or 0) >= req["composite_pct_min"]:
        why.append("acceleration withheld: no assessed topic mastery yet")
    return PacePlan(pace=key, content_volume_multiplier=pp[key]["multiplier"], suggested_sessions_per_week=pp[key]["sessions_per_week"], rationale=why)


def plan_difficulty(eng: EngagementProfile, risk: RiskAssessment, progress: list[TopicProgress], topic_id: str | None = None,
                    policy: dict | None = None) -> DifficultyPlan:
    """Difficulty from assessment evidence only. Engagement/risk drive scaffolding."""
    policy = policy or load_policy(); th = policy["mastery"]["thresholds"]
    scaff = "high" if risk.level == "high" else "medium" if risk.level in ("elevated", "unknown") else "low"
    cand = [p for p in progress if p.mastery_estimate is not None and p.status in ("developing", "established") and (topic_id is None or p.topic_id == topic_id)]
    if not cand:
        return DifficultyPlan(level="core", scaffolding=scaff, basis="default_pending_diagnostic",
                              rationale=["No sufficient COGNEXA assessment evidence for the topic: start at core and run a diagnostic.",
                                         f"Scaffolding '{scaff}' set from risk level '{risk.level}'."])
    m = min(p.mastery_estimate for p in cand) if topic_id is None else cand[0].mastery_estimate
    level = "extension" if m >= th["extension_from"] else "foundational" if m < th["foundational_below"] else "core"
    return DifficultyPlan(level=level, scaffolding=scaff, basis="topic_assessment_evidence",
                          rationale=[f"assessed mastery {m:.2f} -> {level}", f"Scaffolding '{scaff}' set from risk level '{risk.level}'."])


# ---------------------------------------------------------------- recommendations
def _metrics(s: LearnerSnapshot, eng: EngagementProfile, risk: RiskAssessment, progress: list[TopicProgress]) -> dict:
    pct = {i.name: i.percentile for i in eng.indicators}
    ev = [p for p in progress if p.mastery_estimate is not None and p.status in ("developing", "established")]
    return {"absence_band": s.absence_band, "pattern": eng.pattern, "engagement_level": eng.level, "risk_level": risk.level,
            "pct_visited_resources": pct.get("visited_resources"), "pct_announcements_viewed": pct.get("announcements_viewed"),
            "has_topic_evidence": bool(ev), "max_mastery": max((p.mastery_estimate for p in ev), default=None),
            "weakest_topic_mastery": min((p.mastery_estimate for p in ev), default=None)}


def _check(cond: dict, m: dict) -> bool:
    v = m.get(cond["metric"])
    return v is not None and _OPS[cond["op"]](v, cond["value"])  # None = unobserved => rule cannot fire


def recommend(s: LearnerSnapshot, eng: EngagementProfile, risk: RiskAssessment, progress: list[TopicProgress]) -> list[Recommendation]:
    m = _metrics(s, eng, risk, progress); out = []
    for r in load_rules():
        if all(_check(c, m) for c in r["when"]):
            ev = [f"{c['metric']}={m[c['metric']]}" for c in r["when"]]
            if r["code"] == "GAP_REVIEW":
                weak = min((p for p in progress if p.mastery_estimate is not None), key=lambda p: p.mastery_estimate)
                ev.append(f"topic {weak.topic_id} mastery={weak.mastery_estimate:.2f} over {weak.attempts} attempts")
            out.append(Recommendation(code=r["code"], title=r["title"], action=r["action"], rationale=r["rationale"], evidence=ev, priority=r["priority"]))
    return sorted(out, key=lambda x: (x.priority, x.code))


def build_report(s: LearnerSnapshot, progress: list[TopicProgress] | None = None, estimate: ModelEstimate | None = None,
                 topic_id: str | None = None, ref: ReferenceCohort | None = None) -> AdaptiveReport:
    guard_origin(s); progress = progress or []
    eng = profile_engagement(s, ref)
    risk = assess_risk(s, eng, estimate)
    return AdaptiveReport(learner_id=s.learner_id, origin=s.origin, engagement=eng, risk=risk, pace=plan_pace(eng, risk, progress),
                          difficulty=plan_difficulty(eng, risk, progress, topic_id), recommendations=recommend(s, eng, risk, progress),
                          topic_progress=progress, limitations=LIMITATIONS, policy_version=load_policy()["version"])
