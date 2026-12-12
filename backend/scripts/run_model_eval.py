"""Reproducible model evaluation. Run: python scripts/run_model_eval.py
Design: 20% stratified held-out test set touched ONCE; model selection by repeated stratified 5x3 CV on the 80% train split only.
"""
import json, sys, warnings
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")
import joblib, numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, classification_report, confusion_matrix,
                             ConfusionMatrixDisplay, f1_score)
from sklearn.model_selection import GridSearchCV, RepeatedStratifiedKFold, StratifiedKFold, cross_validate, train_test_split
from sklearn.tree import DecisionTreeClassifier
from app.adaptive_learning.dataset import load_clean, TARGET_COL, TARGET_ORDER
from app.adaptive_learning.preprocessing import FEATURE_SETS, PRODUCTION_FEATURE_SET, build_pipeline, feature_columns

SEED = 42
OUT = ROOT.parent / "docs" / "adaptive_learning" / "eval"; OUT.mkdir(parents=True, exist_ok=True)
ART = ROOT / "data" / "xapi_edu" / "artifacts"; ART.mkdir(parents=True, exist_ok=True)
df = load_clean(drop_duplicates=True)  # exact duplicates dropped => no identical rows straddling train/test
y = df[TARGET_COL]
idx_tr, idx_te = train_test_split(df.index, test_size=0.2, stratify=y, random_state=SEED)
tr, te = df.loc[idx_tr], df.loc[idx_te]
print("rows", len(df), "train", len(tr), "test", len(te))

MODELS = {
    "majority_baseline": (lambda: DummyClassifier(strategy="most_frequent"), True),
    "logreg": (lambda: LogisticRegression(max_iter=2000, random_state=SEED), True),
    "decision_tree": (lambda: DecisionTreeClassifier(max_depth=4, min_samples_leaf=10, random_state=SEED), False),
    "random_forest": (lambda: RandomForestClassifier(n_estimators=300, min_samples_leaf=3, random_state=SEED, n_jobs=-1), False),
    "gradient_boosting": (lambda: GradientBoostingClassifier(n_estimators=150, max_depth=2, learning_rate=0.05, random_state=SEED), False),
}
cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=3, random_state=SEED)
scoring = {"acc": "accuracy", "macro_f1": "f1_macro", "bal_acc": "balanced_accuracy"}
rows = []
for fs in FEATURE_SETS:
    for name, (mk, scale) in MODELS.items():
        if name == "majority_baseline" and fs != "engagement": continue
        r = cross_validate(build_pipeline(fs, mk(), scale), tr[feature_columns(fs)], tr[TARGET_COL], cv=cv, scoring=scoring, n_jobs=1)
        rows.append({"feature_set": fs, "model": name, **{k: (round(float(r[f"test_{k}"].mean()), 4), round(float(r[f"test_{k}"].std()), 4)) for k in scoring}})
cvdf = pd.DataFrame(rows)
cvdf["acc_mean"] = cvdf.acc.str[0]; cvdf["macro_f1_mean"] = cvdf.macro_f1.str[0]; cvdf["macro_f1_sd"] = cvdf.macro_f1.str[1]
print(cvdf[["feature_set", "model", "acc_mean", "macro_f1_mean", "macro_f1_sd"]].to_string())
cvdf.drop(columns=["acc_mean", "macro_f1_mean", "macro_f1_sd"]).to_json(OUT / "cv_results.json", orient="records", indent=1)

# --- select among PRODUCTION feature set candidates (no demographics) by CV macro-F1
cand = cvdf[(cvdf.feature_set == PRODUCTION_FEATURE_SET) & (cvdf.model != "majority_baseline")].sort_values("macro_f1_mean", ascending=False)
best_name = cand.iloc[0].model
print("best on production set:", best_name)

# --- light tuning (justified: only on selected family, inner CV on train only)
grids = {
    "logreg": {"clf__C": [0.03, 0.1, 0.3, 1, 3, 10]},
    "random_forest": {"clf__max_depth": [3, 5, None], "clf__min_samples_leaf": [1, 3, 8]},
    "gradient_boosting": {"clf__n_estimators": [75, 150, 300], "clf__max_depth": [1, 2, 3]},
    "decision_tree": {"clf__max_depth": [2, 3, 4, 6], "clf__min_samples_leaf": [5, 10, 20]},
}
mk, scale = MODELS[best_name]
gs = GridSearchCV(build_pipeline(PRODUCTION_FEATURE_SET, mk(), scale), grids[best_name], scoring="f1_macro",
                  cv=StratifiedKFold(5, shuffle=True, random_state=SEED), n_jobs=1)
gs.fit(tr[feature_columns(PRODUCTION_FEATURE_SET)], tr[TARGET_COL])
final = gs.best_estimator_
print("tuned", gs.best_params_, "inner cv macro-F1", round(gs.best_score_, 4))

# --- one-shot test evaluation
Xte = te[feature_columns(PRODUCTION_FEATURE_SET)]; yte = te[TARGET_COL]
pred = final.predict(Xte)
def metrics(y_true, y_pred):
    o = {l: i for i, l in enumerate(TARGET_ORDER)}
    d = np.abs(y_true.map(o).values - pd.Series(y_pred).map(o).values)
    return {"accuracy": round(accuracy_score(y_true, y_pred), 4), "balanced_accuracy": round(balanced_accuracy_score(y_true, y_pred), 4),
            "macro_f1": round(f1_score(y_true, y_pred, average="macro"), 4), "off_by_two_rate (L<->H)": round(float((d == 2).mean()), 4)}
res = {"seed": SEED, "n_train": len(tr), "n_test": len(te), "feature_set": PRODUCTION_FEATURE_SET, "selected_model": best_name,
       "best_params": {k: (v if v is None or isinstance(v, (int, float, str)) else str(v)) for k, v in gs.best_params_.items()},
       "inner_cv_macro_f1": round(float(gs.best_score_), 4), "test": metrics(yte, pred),
       "test_report": classification_report(yte, pred, labels=TARGET_ORDER, output_dict=True, zero_division=0),
       "test_confusion_matrix_LMH": confusion_matrix(yte, pred, labels=TARGET_ORDER).tolist()}
# majority baseline on the same test set
bl = build_pipeline("engagement", DummyClassifier(strategy="most_frequent"), True).fit(tr[feature_columns("engagement")], tr[TARGET_COL])
res["test_majority_baseline"] = metrics(yte, bl.predict(te[feature_columns("engagement")]))
# bootstrap CI for test macro-F1 & accuracy
rng = np.random.default_rng(SEED); accs, f1s = [], []
yv, pv = yte.values, np.asarray(pred)
for _ in range(2000):
    b = rng.integers(0, len(yv), len(yv)); accs.append(accuracy_score(yv[b], pv[b])); f1s.append(f1_score(yv[b], pv[b], average="macro"))
res["test_ci95"] = {"accuracy": [round(float(np.percentile(accs, 2.5)), 3), round(float(np.percentile(accs, 97.5)), 3)],
                    "macro_f1": [round(float(np.percentile(f1s, 2.5)), 3), round(float(np.percentile(f1s, 97.5)), 3)]}
# demographics audit: same model family on audit set, CV only (test untouched)
aud = cvdf[(cvdf.feature_set == "audit_all_incl_demographics") & (cvdf.model == best_name)].iloc[0]
prod = cvdf[(cvdf.feature_set == PRODUCTION_FEATURE_SET) & (cvdf.model == best_name)].iloc[0]
res["demographic_audit"] = {"model": best_name, "cv_macro_f1_production": prod.macro_f1_mean, "cv_macro_f1_with_demographics": aud.macro_f1_mean}
# leakage-style sanity: absence_band alone, engagement alone
res["cv_sanity"] = {r.feature_set + "/" + r.model: r.macro_f1_mean for r in cvdf.itertuples() if r.model == best_name}
# permutation importance on test (explainability) -- original feature level
pi = permutation_importance(final, Xte, yte, scoring="f1_macro", n_repeats=30, random_state=SEED, n_jobs=1)
imp = pd.DataFrame({"feature": Xte.columns, "mean_drop_macro_f1": pi.importances_mean.round(4), "sd": pi.importances_std.round(4)}).sort_values("mean_drop_macro_f1", ascending=False)
res["permutation_importance"] = imp.to_dict("records")
# per-gender error audit (descriptive)
g = te.assign(pred=pred)
res["error_rate_by_gender"] = {k: round(float((v[TARGET_COL] != v.pred).mean()), 3) for k, v in g.groupby("gender")}
res["n_test_by_gender"] = g.gender.value_counts().to_dict()
json.dump(res, open(OUT / "model_evaluation.json", "w"), indent=1, default=str)
joblib.dump(final, ART / "performance_band_model.joblib")
json.dump({"feature_set": PRODUCTION_FEATURE_SET, "columns": feature_columns(PRODUCTION_FEATURE_SET), "model": best_name,
           "target_order": TARGET_ORDER, "trained_rows": len(tr), "seed": SEED, "sklearn": __import__("sklearn").__version__,
           "warning": "Predicts the xAPI 'Class' band (L/M/H overall grade) from engagement/absence. NOT topic mastery."},
          open(ART / "model_card.json", "w"), indent=1)
fig, ax = plt.subplots(figsize=(4.5, 4)); ConfusionMatrixDisplay.from_predictions(yte, pred, labels=TARGET_ORDER, ax=ax, cmap="Blues"); ax.set_title(f"{best_name} test CM (n={len(yte)})")
plt.tight_layout(); plt.savefig(OUT / "confusion_matrix.png", dpi=130); plt.close()
fig, ax = plt.subplots(figsize=(6, 3.5)); imp.set_index("feature").mean_drop_macro_f1.sort_values().plot.barh(ax=ax, color="#30638e"); ax.set_title("Permutation importance (test, macro-F1 drop)")
plt.tight_layout(); plt.savefig(OUT / "permutation_importance.png", dpi=130); plt.close()
print(json.dumps({k: res[k] for k in ["selected_model","best_params","inner_cv_macro_f1","test","test_majority_baseline","test_ci95","test_confusion_matrix_LMH","demographic_audit","error_rate_by_gender","n_test_by_gender"]}, indent=1))
print(imp.to_string())
