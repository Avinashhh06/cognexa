"""Leakage-safe preprocessing. Everything is a sklearn Pipeline step => fitted on training folds only."""
from __future__ import annotations

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from .dataset import ENGAGEMENT_COLS

ABSENCE_ORDER = ["Under-7", "Above-7"]

# Named feature sets. Demographic set exists ONLY for fairness audit, never for production.
FEATURE_SETS: dict[str, dict[str, list[str]]] = {
    "engagement": {"num": ENGAGEMENT_COLS, "ord": [], "cat": []},
    "engagement_absence": {"num": ENGAGEMENT_COLS, "ord": ["absence_band"], "cat": []},
    "engagement_absence_context": {"num": ENGAGEMENT_COLS, "ord": ["absence_band"], "cat": ["stage", "course", "semester"]},
    "plus_parent": {"num": ENGAGEMENT_COLS, "ord": ["absence_band"],
                    "cat": ["stage", "course", "semester", "parent_relation",
                            "parent_answered_survey", "parent_school_satisfaction"]},
    "audit_all_incl_demographics": {"num": ENGAGEMENT_COLS, "ord": ["absence_band"],
                                    "cat": ["stage", "grade", "section", "course", "semester", "parent_relation",
                                            "parent_answered_survey", "parent_school_satisfaction",
                                            "gender", "nationality", "place_of_birth"]},
}
PRODUCTION_FEATURE_SET = "engagement_absence_context"


def feature_columns(name: str) -> list[str]:
    fs = FEATURE_SETS[name]
    return fs["num"] + fs["ord"] + fs["cat"]


def build_preprocessor(name: str, scale: bool = True) -> ColumnTransformer:
    fs = FEATURE_SETS[name]
    parts = []
    if fs["num"]:
        parts.append(("num", StandardScaler() if scale else "passthrough", fs["num"]))
    if fs["ord"]:
        parts.append(("ord", OrdinalEncoder(categories=[ABSENCE_ORDER] * len(fs["ord"])), fs["ord"]))
    if fs["cat"]:
        parts.append(("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=5, sparse_output=False), fs["cat"]))
    return ColumnTransformer(parts, verbose_feature_names_out=False)


def build_pipeline(name: str, estimator, scale: bool = True) -> Pipeline:
    return Pipeline([("prep", build_preprocessor(name, scale)), ("clf", estimator)])
