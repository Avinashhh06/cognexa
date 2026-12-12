"""SYNTHETIC DEMO personas. Fabricated for tests only; origin=synthetic_demo, ids prefixed 'demo-'. Never real learners."""
from datetime import datetime, timedelta
from app.adaptive_learning.schemas import DataOrigin, LearnerSnapshot, MasteryEvidence

def snap(lid="demo-a", **kw):
    base = dict(learner_id=lid, origin=DataOrigin.SYNTHETIC_DEMO, course="IT", stage="MiddleSchool", semester="F",
                raised_hands=50, visited_resources=65, announcements_viewed=33, discussion_participation=40, absence_band="Under-7")
    base.update(kw); return LearnerSnapshot(**base)

AT_RISK = dict(raised_hands=5, visited_resources=8, announcements_viewed=3, discussion_participation=15, absence_band="Above-7")
STRONG = dict(raised_hands=90, visited_resources=95, announcements_viewed=80, discussion_participation=85, absence_band="Under-7")
PASSIVE = dict(raised_hands=5, visited_resources=95, announcements_viewed=60, discussion_participation=15, absence_band="Under-7")

def ev(lid, topic, scores, start=datetime(2026, 1, 1), step_days=3):
    return [MasteryEvidence(learner_id=lid, topic_id=topic, score_fraction=s, max_points=10, assessed_at=start + timedelta(days=i * step_days)) for i, s in enumerate(scores)]
