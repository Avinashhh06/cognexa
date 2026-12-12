"""Measure how the deterministic risk rules line up with the real performance band (in-sample: weights are policy, not fitted)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import pandas as pd
from sklearn.metrics import roc_auc_score
from app.adaptive_learning.dataset import load_clean, TARGET_COL
from app.adaptive_learning.engine import build_report
from app.adaptive_learning.schemas import LearnerSnapshot
df = load_clean(); rows = []
for i, r in df.iterrows():
    s = LearnerSnapshot(learner_id=f"xapi-row-{i}", origin="reference_dataset", course=r.course, stage=r.stage, semester=r.semester,
                        raised_hands=int(r.raised_hands), visited_resources=int(r.visited_resources), announcements_viewed=int(r.announcements_viewed),
                        discussion_participation=int(r.discussion_participation), absence_band=r.absence_band)
    rep = build_report(s); rows.append({"band": r[TARGET_COL], "score": rep.risk.score, "level": rep.risk.level, "pace": rep.pace.pace})
o = pd.DataFrame(rows)
res = {"n": len(o), "auc_low_band_vs_rest": round(roc_auc_score(o.band == "L", o.score), 3),
       "level_by_band_pct": (pd.crosstab(o.level, o.band, normalize="columns") * 100).round(1).reindex(columns=["L", "M", "H"]).to_dict("index"),
       "level_counts": o.level.value_counts().to_dict(), "pace_counts": o.pace.value_counts().to_dict(),
       "level_by_band_counts": pd.crosstab(o.level, o.band).reindex(columns=["L", "M", "H"]).to_dict("index"),
       "caveat": "in-sample; policy weights set by hand, not fitted; cohort is a single school"}
out = ROOT.parent / "docs" / "adaptive_learning" / "eval"; out.mkdir(parents=True, exist_ok=True)
(out / "rule_validation.json").write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))
