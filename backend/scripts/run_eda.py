"""Reproducible EDA. Writes figures + stats JSON to docs/adaptive_learning/eda/. Run: python scripts/run_eda.py"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np, pandas as pd, seaborn as sns
from scipy import stats
from app.adaptive_learning.dataset import *

OUT = ROOT.parent / "docs" / "adaptive_learning" / "eda"; OUT.mkdir(parents=True, exist_ok=True)
raw = load_raw(); df, rep = clean(raw, drop_duplicates=False)
T = TARGET_COL; ORD = TARGET_ORDER
pal = {"L": "#d1495b", "M": "#edae49", "H": "#00798c"}
S = {"cleaning": rep, "shape_raw": list(raw.shape), "dtypes": {c: str(t) for c, t in raw.dtypes.items()}}
S["target"] = df[T].value_counts().reindex(ORD).to_dict()
S["target_pct"] = (df[T].value_counts(normalize=True).reindex(ORD) * 100).round(1).to_dict()
S["numeric_describe"] = df[ENGAGEMENT_COLS].describe().round(2).to_dict()
S["cardinality"] = {c: int(df[c].nunique()) for c in CATEGORICAL_COLS}
# outliers (IQR)
out = {}
for c in ENGAGEMENT_COLS:
    q1, q3 = df[c].quantile([.25, .75]); i = q3 - q1
    out[c] = int(((df[c] < q1 - 1.5 * i) | (df[c] > q3 + 1.5 * i)).sum())
S["iqr_outliers"] = out
S["zeros"] = {c: int((df[c] == 0).sum()) for c in ENGAGEMENT_COLS}
# per-class means
S["class_means"] = df.groupby(T)[ENGAGEMENT_COLS].mean().reindex(ORD).round(1).to_dict("index")
# Kruskal-Wallis per numeric
S["kruskal"] = {c: {"H": round(float(stats.kruskal(*[g[c] for _, g in df.groupby(T)])[0]), 1),
                    "p": float(stats.kruskal(*[g[c] for _, g in df.groupby(T)])[1])} for c in ENGAGEMENT_COLS}
# Cramer's V for categoricals vs target
def cramers(a, b):
    ct = pd.crosstab(a, b); chi2 = stats.chi2_contingency(ct)[0]; n = ct.values.sum()
    k = min(ct.shape) - 1
    return float(np.sqrt(chi2 / (n * k)))
S["cramers_v"] = {c: round(cramers(df[c], df[T]), 3) for c in CATEGORICAL_COLS}
S["class_by_absence"] = (pd.crosstab(df.absence_band, df[T], normalize="index") * 100).round(1).reindex(columns=ORD).to_dict("index")
S["class_by_gender"] = (pd.crosstab(df.gender, df[T], normalize="index") * 100).round(1).reindex(columns=ORD).to_dict("index")
S["class_by_stage"] = (pd.crosstab(df.stage, df[T], normalize="index") * 100).round(1).reindex(columns=ORD).to_dict("index")
S["class_by_course"] = (pd.crosstab(df.course, df[T], normalize="index") * 100).round(1).reindex(columns=ORD).to_dict("index")
S["course_counts"] = df.course.value_counts().to_dict()
S["class_by_parent_survey"] = (pd.crosstab(df.parent_answered_survey, df[T], normalize="index") * 100).round(1).reindex(columns=ORD).to_dict("index")
S["nationality_top"] = df.nationality.value_counts().head(5).to_dict()
S["nationality_eq_birthplace_pct"] = round(float((df.nationality == df.place_of_birth).mean() * 100), 1)
# stage vs grade redundancy
S["stage_grade_crosstab"] = pd.crosstab(df.grade, df.stage).to_dict("index")
# confounding: grade/stage/course vs absence & class
S["spearman"] = df[ENGAGEMENT_COLS].corr("spearman").round(2).to_dict()
S["spearman_vs_ordinal_target"] = {c: round(float(stats.spearmanr(df[c], df[T].map({'L':0,'M':1,'H':2}))[0]), 3) for c in ENGAGEMENT_COLS}
# thresholds seen in target: any per-feature near-perfect separation?
S["absence_Above7_H_count"] = int(((df.absence_band == "Above-7") & (df[T] == "H")).sum())
S["absence_Above7_n"] = int((df.absence_band == "Above-7").sum())
# per-course n small -> flag
S["courses_n_lt_30"] = [k for k, v in S["course_counts"].items() if v < 30]
json.dump(S, open(OUT / "eda_stats.json", "w"), indent=2, default=str)

sns.set_theme(style="whitegrid", font_scale=.9)
fig, ax = plt.subplots(1, 3, figsize=(13, 3.6))
sns.countplot(x=T, data=df, order=ORD, palette=pal, ax=ax[0], hue=T, legend=False); ax[0].set_title("Target: performance band")
sns.countplot(x="gender", data=df, hue=T, hue_order=ORD, palette=pal, ax=ax[1]); ax[1].set_title("Gender x band")
sns.countplot(x="absence_band", data=df, hue=T, hue_order=ORD, palette=pal, ax=ax[2]); ax[2].set_title("Absence x band")
plt.tight_layout(); plt.savefig(OUT / "01_target_and_absence.png", dpi=130); plt.close()

fig, ax = plt.subplots(2, 4, figsize=(15, 6))
for i, c in enumerate(ENGAGEMENT_COLS):
    sns.histplot(df[c], bins=20, ax=ax[0, i], color="#30638e"); ax[0, i].set_title(c)
    sns.boxplot(x=T, y=c, data=df, order=ORD, palette=pal, ax=ax[1, i], hue=T, legend=False)
plt.tight_layout(); plt.savefig(OUT / "02_numeric_distributions.png", dpi=130); plt.close()

plt.figure(figsize=(5, 4)); sns.heatmap(df[ENGAGEMENT_COLS].corr("spearman"), annot=True, cmap="mako", vmin=0, vmax=1)
plt.title("Spearman correlation"); plt.tight_layout(); plt.savefig(OUT / "03_correlation.png", dpi=130); plt.close()

fig, ax = plt.subplots(1, 3, figsize=(15, 4))
for a, c in zip(ax, ["stage", "course", "parent_school_satisfaction"]):
    ct = (pd.crosstab(df[c], df[T], normalize="index") * 100)[ORD]
    ct.plot(kind="bar", stacked=True, ax=a, color=[pal[k] for k in ORD]); a.set_title(f"{c}: % band"); a.set_ylabel("%"); a.tick_params(axis="x", rotation=45)
plt.tight_layout(); plt.savefig(OUT / "04_categorical_vs_band.png", dpi=130); plt.close()
print(json.dumps({k: S[k] for k in ["cleaning","target","target_pct","iqr_outliers","zeros","class_means","kruskal","cramers_v","class_by_absence","nationality_eq_birthplace_pct","spearman_vs_ordinal_target","absence_Above7_H_count","absence_Above7_n","courses_n_lt_30"]}, indent=1, default=str))
