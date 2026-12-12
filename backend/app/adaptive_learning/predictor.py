"""Wrapper around the trained xAPI band model. Returns None (never a guess) if model or inputs are unavailable."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .schemas import LearnerSnapshot, ModelEstimate

ART = Path(__file__).resolve().parents[2] / "data" / "xapi_edu" / "artifacts"


@lru_cache(maxsize=1)
def _load():
    import joblib
    card = json.loads((ART / "model_card.json").read_text())
    return joblib.load(ART / "performance_band_model.joblib"), card


def predict_band(s: LearnerSnapshot) -> ModelEstimate | None:
    try:
        model, card = _load()
    except (FileNotFoundError, ImportError):
        return None
    cols = card["columns"]
    row = {c: getattr(s, c, None) for c in cols}
    if any(v is None for v in row.values()):
        return None  # incomplete learner => no prediction; missing attributes are never imputed
    proba = model.predict_proba(pd.DataFrame([row]))[0]
    probs = {str(c): round(float(p), 4) for c, p in zip(model.classes_, proba)}
    s_ = sum(probs.values()); probs = {k: v / s_ for k, v in probs.items()}
    return ModelEstimate(band_probabilities=probs, most_likely_band=max(probs, key=probs.get), model_name=card["model"])
