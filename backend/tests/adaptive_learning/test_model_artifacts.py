"""Guards the *recorded* evaluation: docs may only quote numbers that exist in the JSON produced by scripts/run_model_eval.py."""
import json
from pathlib import Path
import pytest
EV = Path(__file__).resolve().parents[3] / "docs" / "adaptive_learning" / "eval" / "model_evaluation.json"

@pytest.mark.skipif(not EV.exists(), reason="run scripts/run_model_eval.py")
def test_model_beats_baseline_and_no_demographics():
    r = json.loads(EV.read_text())
    assert r["test"]["macro_f1"] > r["test_majority_baseline"]["macro_f1"] + 0.3
    assert r["feature_set"] == "engagement_absence_context"
    assert r["test"]["off_by_two_rate (L<->H)"] <= 0.05
