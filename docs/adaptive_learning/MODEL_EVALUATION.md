# Model Evaluation

Code: `backend/scripts/run_model_eval.py`. Raw results: `docs/adaptive_learning/eval/{cv_results,model_evaluation}.json`. All figures below were produced by executing that script (seed 42).

## Is a model justified?
Partly. Engagement and absence clearly separate the bands (see DATASET_ANALYSIS), so a baseline classifier is meaningful and beats the majority baseline by a wide margin. But n = 478 from one school/term with no IDs, concurrent features, and a 3‑class target → performance is **moderate** and must not be used for individual high‑stakes decisions. The deterministic rule engine is the primary mechanism; the model is an advisory second opinion.

## Models compared (repeated stratified 5×3 CV, training split; macro‑F1 mean ± sd)
| Feature set | Majority | LogReg | Tree (d≤4) | RandomForest | GradBoost |
|---|---|---|---|---|---|
| engagement | 0.205 | 0.639±.038 | 0.611±.041 | 0.679±.054 | 0.666±.058 |
| engagement_absence | – | 0.740±.045 | 0.691±.056 | 0.740±.026 | 0.735±.047 |
| **engagement_absence_context (production)** | – | **0.735±.043** | 0.683±.054 | 0.734±.031 | 0.732±.036 |
| plus_parent | – | 0.779±.042 | 0.706±.043 | 0.758±.054 | 0.756±.034 |
| audit incl. demographics | – | 0.755±.041 | 0.703±.042 | 0.790±.049 | 0.759±.030 |

Observations: adding absence gives ≈ +0.06–0.10 macro‑F1; context features add nothing measurable (differences ≪ sd); parent variables add ≈ +0.04; demographics add ≈ +0.02 (LogReg) – not worth the fairness cost. Model families are statistically indistinguishable on the production set → simplest, most explainable model (logistic regression) selected (highest mean, ties within noise).

## Tuning
Only `C` for logistic regression (grid 0.03–10, inner CV on train): best C = 1 (inner CV macro‑F1 0.745). Tuning justified as cheap; not extended to other families.

## Held‑out test (n = 96, evaluated once)
| Metric | Model | Majority baseline |
|---|---|---|
| Accuracy | 0.698 (95 % bootstrap CI 0.604–0.781) | 0.438 |
| Balanced accuracy | 0.716 | 0.333 |
| Macro‑F1 | 0.708 (CI 0.615–0.791) | 0.203 |
| L↔H confusions | 0 / 96 | – |

Per class (precision / recall / F1): L 0.75 / 0.84 / 0.79 · M 0.67 / 0.62 / 0.64 · H 0.69 / 0.69 / 0.69.

Confusion matrix (rows true, cols predicted; order L, M, H):
```
      L   M   H
L    21   4   0
M     7  26   9
H     0   9  20
```
Figure: `eval/confusion_matrix.png`. All errors are adjacent‑band; the middle band is hardest.

Caveat: CIs are wide because test n = 96; CV (0.735) and test (0.708) agree within noise.

## Explainability
Logistic regression is linear on standardised inputs. Permutation importance on test (macro‑F1 drop): absence_band 0.145, raised_hands 0.101, visited_resources 0.089, announcements_viewed 0.074, discussion_participation 0.024, course 0.012, semester 0.010, stage −0.007 (≈0). Figure: `eval/permutation_importance.png`.

## Fairness check (descriptive)
Demographics excluded. Test error rate: F 0.341 (n = 41), M 0.273 (n = 55) — difference not statistically assessable at this size; monitor when real data exists.

## Rule‑engine validation (`scripts/validate_rules.py`, in‑sample)
Hand‑set policy weights (not fitted) applied to all 478 rows: AUC for "band L vs rest" = 0.957. Risk level vs band: high → L 87 / M 11 / H 0; elevated → L 35 / M 75 / H 6; low → L 3 / M 125 / H 136. **In‑sample and designed after viewing this data**, therefore optimistic and not comparable with the model's held‑out 3‑class metrics.

## Not claimed
No claim of topic mastery, grade prediction, or generalisation beyond this cohort. Model artifact: `backend/data/xapi_edu/artifacts/performance_band_model.joblib` (+ `model_card.json`); sklearn 1.9.1 — retrain if the sklearn version changes.
