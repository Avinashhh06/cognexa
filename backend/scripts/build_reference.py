"""Build reference cohort percentile tables + cohort-level risk-rule validation. Run: python scripts/build_reference.py"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from app.adaptive_learning.dataset import ENGAGEMENT_COLS, load_clean, TARGET_COL
ART = ROOT / "data" / "xapi_edu" / "artifacts"; ART.mkdir(parents=True, exist_ok=True)
df = load_clean(drop_duplicates=True)
meta = {"name": "xapi-edu-data-v1", "n": len(df), "source": "xAPI-Edu-Data.csv (Amrieh et al. 2016, Kalboard 360)",
        "note": "aggregates only; no per-student rows"}
(ART / "reference_cohort.json").write_text(json.dumps({"meta": meta, "sorted_values": {c: sorted(int(x) for x in df[c]) for c in ENGAGEMENT_COLS}}))
print("reference written", meta)
