"""Load + validate the xAPI-Edu-Data dataset.

Source: Amrieh, Hamtini & Aljarah (2016), "Mining Educational Data to Predict
Student's Academic Performance using Ensemble Methods" (Kalboard 360 LMS,
collected via the xAPI learner-activity tracker). 480 rows, 16 features + target.

Cleaning here is deliberately minimal and fully logged. No value is invented.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "xapi_edu"
RAW_PATH = DATA_DIR / "raw" / "xAPI-Edu-Data.csv"

TARGET = "Class"
TARGET_ORDER = ["L", "M", "H"]  # ordinal: Low < Medium < High

# Raw header -> canonical snake_case. Raw typos kept only in this mapping.
RENAME = {
    "gender": "gender",
    "NationalITy": "nationality",
    "PlaceofBirth": "place_of_birth",
    "StageID": "stage",
    "GradeID": "grade",
    "SectionID": "section",
    "Topic": "course",  # NOT a curriculum topic: the course the student is enrolled in
    "Semester": "semester",
    "Relation": "parent_relation",
    "raisedhands": "raised_hands",
    "VisITedResources": "visited_resources",
    "AnnouncementsView": "announcements_viewed",
    "Discussion": "discussion_participation",
    "ParentAnsweringSurvey": "parent_answered_survey",
    "ParentschoolSatisfaction": "parent_school_satisfaction",
    "StudentAbsenceDays": "absence_band",
    "Class": "performance_band",
}
TARGET_COL = RENAME[TARGET]

# Value typos / inconsistent casing observed in the raw file (verified in EDA).
VALUE_FIXES = {
    "nationality": {"KW": "Kuwait", "lebanon": "Lebanon", "Tunis": "Tunisia",
                    "Lybia": "Libya", "venzuela": "Venezuela", "SaudiArabia": "SaudiArabia"},
    "place_of_birth": {"KuwaIT": "Kuwait", "lebanon": "Lebanon", "Tunis": "Tunisia",
                       "Lybia": "Libya", "venzuela": "Venezuela"},
}

ENGAGEMENT_COLS = ["raised_hands", "visited_resources", "announcements_viewed", "discussion_participation"]
CATEGORICAL_COLS = ["gender", "nationality", "place_of_birth", "stage", "grade", "section", "course",
                    "semester", "parent_relation", "parent_answered_survey",
                    "parent_school_satisfaction", "absence_band"]

EXPECTED_ROWS = 480
EXPECTED_COLS = 17


class DatasetValidationError(ValueError):
    pass


def load_raw(path: Path | str = RAW_PATH) -> pd.DataFrame:
    return pd.read_csv(path)


def clean(df: pd.DataFrame, drop_duplicates: bool = True) -> tuple[pd.DataFrame, dict]:
    """Rename, fix labelled typos, validate, optionally drop exact duplicates. Returns (df, report)."""
    missing = set(RENAME) - set(df.columns)
    if missing:
        raise DatasetValidationError(f"missing columns: {sorted(missing)}")
    out = df[list(RENAME)].rename(columns=RENAME).copy()
    report: dict = {"rows_in": len(out), "missing_cells": int(out.isna().sum().sum())}
    if report["missing_cells"]:
        raise DatasetValidationError("unexpected missing values; no imputation policy defined for raw data")
    for col, fixes in VALUE_FIXES.items():
        out[col] = out[col].replace(fixes)
    for col in ENGAGEMENT_COLS:
        if not out[col].between(0, 100).all():
            raise DatasetValidationError(f"{col} outside 0-100")
    bad = set(out[TARGET_COL]) - set(TARGET_ORDER)
    if bad:
        raise DatasetValidationError(f"unknown target labels {bad}")
    report["duplicates_found"] = int(out.duplicated().sum())
    if drop_duplicates:
        out = out.drop_duplicates().reset_index(drop=True)
    report["rows_out"] = len(out)
    return out, report


def load_clean(path: Path | str = RAW_PATH, drop_duplicates: bool = True) -> pd.DataFrame:
    return clean(load_raw(path), drop_duplicates)[0]
