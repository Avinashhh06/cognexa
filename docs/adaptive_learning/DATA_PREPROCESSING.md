# Data Preprocessing

Code: `backend/app/adaptive_learning/dataset.py`, `preprocessing.py`. Tests: `backend/tests/adaptive_learning/test_dataset_and_preprocessing.py`.

## Stage 1 — deterministic cleaning (`dataset.clean`)
| Step | Decision | Why |
|---|---|---|
| Schema check | Fail if any of 17 columns missing | no silent column invention |
| Rename | snake_case, `Topic`→`course`, `Class`→`performance_band` | `Topic` is a course, avoids confusion with curriculum topics |
| Value fixes | map the known typos (`KW`→Kuwait, `lebanon`, `Tunis`, `Lybia`, `venzuela`, `KuwaIT`) | verified in EDA |
| Missing | none present; **raise** if any appear | no imputation policy exists for raw data; never invent attributes |
| Range | engagement ∈ [0,100], target ∈ {L,M,H} else raise | |
| Duplicates | drop 2 exact duplicate rows for modelling (478) | avoid identical rows across train/test |

Outliers: none by IQR; zeros kept.

## Stage 2 — model preprocessing (sklearn `Pipeline`, fitted on training data only)
- Numeric engagement (4): `StandardScaler` for logistic regression; passthrough for trees.
- `absence_band`: ordinal encode `Under-7`=0, `Above-7`=1 (unknown value raises).
- Categoricals: `OneHotEncoder(handle_unknown="ignore", min_frequency=5)`.
- Target: kept as L/M/H strings; ordinal order stored in `TARGET_ORDER`.
- Tests assert scaler means equal *training‑fold* means, and that unseen categories are ignored.

## Feature sets (`FEATURE_SETS`)
| Set | Features | Role |
|---|---|---|
| engagement | 4 counters | ablation |
| engagement_absence | + absence_band | ablation |
| **engagement_absence_context** | + stage, course, semester | **production** |
| plus_parent | + parent survey/relation/satisfaction | ablation (sensitive, not actionable) |
| audit_all_incl_demographics | + gender, nationality, place_of_birth, grade, section | fairness audit only |

Excluded from production: gender, nationality, place of birth (protected/sensitive attributes; not causal; unacceptable as a basis for adaptation), grade (≈stage), section (administrative), parent variables (not learner behaviour; privacy).

## Split strategy
- Stratified 80/20 hold‑out (`random_state=42`): 382 train / 96 test. Test set touched **once**, after model and hyper‑parameters are fixed.
- Model selection: repeated stratified 5‑fold × 3 CV **on the training split only**; tuning via inner stratified 5‑fold `GridSearchCV`.

## Reference cohort
`scripts/build_reference.py` stores sorted engagement values (aggregates only, no rows) to give mid‑rank percentiles. Rebuilt deterministically from the CSV.

Reproduce everything: `python scripts/build_reference.py && python scripts/run_eda.py && python scripts/run_model_eval.py && python scripts/validate_rules.py` (re-run verified: outputs byte‑identical).
