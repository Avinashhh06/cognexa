# ID3 Handoff — Agentic AI + Adaptive Learning (branch `feature/agentic-ai`)

## 1. Dataset
- **xAPI-Edu-Data.csv** ("Students' Academic Performance Dataset", Amrieh et al. 2016, Kalboard 360 LMS), supplied by project owner. 480 rows × 17 cols, 0 missing, 2 exact duplicates (→ 478). Public benchmark, **not COGNEXA learner data**. Licence unverified from file — check before redistributing (raw copy is in `backend/data/xapi_edu/raw/`).
- Schema, EDA, leakage analysis: `docs/adaptive_learning/DATASET_ANALYSIS.md`.

## 2. Feature mapping
| Feature | Actual meaning | Intended use | Limitation |
|---|---|---|---|
| raised_hands (0–100) | LMS count of hand‑raising events | participation / engagement | definition of unit unknown; ≠ understanding |
| visited_resources (0–99) | resource page visits | engagement, study habit | visits ≠ learning |
| announcements_viewed (0–98) | announcements opened | communication follow‑through | weak signal |
| discussion_participation (1–99) | discussion forum activity | collaborative engagement | weakest correlate (ρ 0.32) |
| absence_band | days absent Under‑7 / Above‑7 | risk flag (strongest signal) | 2 levels only; near‑separating of H |
| performance_band `Class` | L/M/H overall grade band | model target / validation | **not topic mastery**; term‑end outcome |
| course (`Topic`) | course enrolled in | context | not a curriculum topic; 6 courses n<30 |
| stage, semester | school stage, term | context | weak |
| gender, nationality, place_of_birth, grade, section | demographics/admin | **excluded** (audit only) | protected/sensitive; confounded |
| parent_* (3) | parent survey/relation/satisfaction | ablation only | not learner behaviour; privacy |

No feature measures topic mastery, knowledge gaps or trends. Those come only from COGNEXA assessment evidence.

## 3. Preprocessing
Details: `docs/adaptive_learning/DATA_PREPROCESSING.md`. Typos normalised, fail on missing/out‑of‑range, duplicates dropped, sklearn Pipeline fitted on train only, stratified 80/20 split seed 42, CV on train only. Outputs verified byte‑identical on re‑run.

## 4. Model (measured)
Logistic regression (C=1), features: 4 engagement counters + absence band + stage/course/semester. CV macro‑F1 0.735±0.043; held‑out test (n=96): accuracy 0.698 (CI 0.604–0.781), macro‑F1 0.708 (CI 0.615–0.791); majority baseline accuracy 0.438 / macro‑F1 0.203; no L↔H confusions. **Moderate; advisory only.** Full tables: `MODEL_EVALUATION.md`.

## 5. Adaptive logic
`docs/adaptive_learning/ADAPTIVE_ENGINE.md`. Rules/thresholds in `config/*.yaml`; difficulty only from assessment evidence; engagement drives scaffolding, risk flags, pace.

## 6. Agents & workflow
Implemented: Learner Profiler, Study Planner (deterministic weekly plan), Quality & Safety (regex rules + Guardrails AI validator adapter), LangGraph **adaptive‑learning** workflow, thin FastAPI router. Not implemented: onboarding, curriculum generation, assignment generation, assessment evaluation, tutoring workflows; Curriculum Planner, Assignment Generator, Assessment Evaluator, AI Tutor agents. See `docs/agents/`.

## 7. Required from Account 1 (PROPOSED — none exists in repo today)
Python Protocols in `backend/app/agents/contracts.py`:
- `LLMGateway.generate_structured(prompt, response_model, timeout_s) -> BaseModel` (central gateway; keys stay there).
- `AccessPolicy.can_view_learner(requester_id, learner_id) -> bool` (from real roles/enrolment).
- `LearnerSnapshotRepository.get_snapshot(learner_id) -> LearnerSnapshot | None` — the 4 counters normalised to the same 0–100 definition as the xAPI tracker, `absence_band`, `course`, `stage`, `semester`. **Must agree the definition** or percentiles are not comparable.
- `AssessmentEvidenceRepository.list_evidence(learner_id, topic_ids) -> list[MasteryEvidence]` (topic_id, score_fraction 0–1, max_points, assessed_at, difficulty).
- Suggested tables (Account 1 owns; no migration written by me): `engagement_snapshots`, `assessment_attempts`.
- Endpoints (implemented as a router factory, `backend/app/api/adaptive_learning.py`; **Account 1 decides whether/where to mount**): `GET /learners/{learner_id}/adaptive-report?topic_id=&include_llm=` → `{status, report: AdaptiveReport, warnings}` and `GET /learners/{learner_id}/study-plan?topics=&days=` → `{status, plan: WeeklyStudyPlan, warnings}`. Mount with `app.include_router(create_adaptive_router(get_deps, get_requester_id), prefix="/api/v1")`, where `get_requester_id` MUST be Account 1's authenticated-user dependency. Status map: `forbidden→403`, `not_found→404`, `invalid_report→500`, bad weekday→422, `degraded→200` + warnings; error bodies are generic (no learner data).
- Account 2: `RAGClient.retrieve(query, topic_ids, top_k)` placeholder only; unused so far.

## 8. Response structure for Account 4
`AdaptiveReport` (Pydantic, `app/adaptive_learning/schemas.py`) fields: `learner_id, origin, engagement{complete, indicators[{name,value,percentile}], composite_percentile, level, pattern}, risk{level, score, flags[{code,weight,evidence}], model_estimate{band_probabilities, most_likely_band, caveat}|null, notes}, pace{pace, content_volume_multiplier, suggested_sessions_per_week, rationale}, difficulty{level, scaffolding, basis, rationale}, recommendations[{code,title,action,rationale,evidence,priority,llm_elaboration|null}], topic_progress[{topic_id, attempts, mastery_estimate, status, trend}], limitations[], policy_version`. UI should display `limitations`, show `model_estimate.caveat`, label `origin=synthetic_demo` visibly, and show `mastery_estimate` only when `status ∈ developing|established`.

## 9. Dependencies / env
`backend/requirements.txt` (runtime: numpy, pandas, scipy, scikit‑learn, joblib, PyYAML, pydantic, langgraph, fastapi — pinned) and `backend/requirements-dev.txt` (+ pytest, httpx, matplotlib, seaborn, **deepeval, guardrails‑ai**). DeepEval/Guardrails are dev/CI‑only and used without any LLM judge, hub validator or API key; **the team has not yet agreed to these dependencies — confirm or drop.** Merge pins with Account 1's requirements. Env: `COGNEXA_ENV` (`production` rejects synthetic learners); tests set `DEEPEVAL_TELEMETRY_OPT_OUT=YES`, `OTEL_SDK_DISABLED=true` (DeepEval/Guardrails otherwise attempt telemetry exports). CI: `.github/workflows/agentic-ai-ci.yml` (Python 3.12; pytest + reproducibility check of eval JSONs) — **not yet executed on GitHub**.

## 10. Files
- `backend/app/adaptive_learning/`: `dataset.py, preprocessing.py, reference.py, schemas.py, engine.py, mastery.py, planner.py, predictor.py, config/{policy,recommendation_rules}.yaml`
- `backend/app/agents/`: `contracts.py, quality_safety.py, guardrails_validators.py, learner_profiler.py, study_planner.py, workflows/adaptive_learning_workflow.py`; `backend/app/api/adaptive_learning.py`
- `backend/scripts/`: `run_eda.py, run_model_eval.py, build_reference.py, validate_rules.py`
- `backend/data/xapi_edu/`: `raw/xAPI-Edu-Data.csv`, `artifacts/{performance_band_model.joblib, model_card.json, reference_cohort.json}`
- `backend/requirements.txt`, `backend/requirements-dev.txt`, `.github/workflows/agentic-ai-ci.yml`
- `backend/tests/`: `conftest.py, test_api_integration.py, adaptive_learning/*, agents/*`
- `docs/adaptive_learning/{DATASET_ANALYSIS,DATA_PREPROCESSING,MODEL_EVALUATION,ADAPTIVE_ENGINE}.md` + `eda/`, `eval/`; `docs/agents/{AGENT_ARCHITECTURE,LANGGRAPH_WORKFLOWS}.md`; `.gitignore`.
- Only pre‑existing file touched: `backend/app/adaptive_learning/__init__.py` (docstring). No Account 1/2 files modified.

## 11. Tests run
`cd backend && python -m pytest tests -q` → **96 passed** on Python **3.12.3** with the pinned `requirements-dev.txt` (clean uv venv), and 96 passed on 3.13. Breakdown: dataset+preprocessing 12, engine 15, mastery+predictor 13, planner 10, safety+workflow 24, Guardrails AI + DeepEval 11, API integration (real router + real LangGraph workflow, in‑memory fakes for Account 1 access/repos/LLM) 10, artifact guard 1. Covers invalid input, missing data, leakage guards, cross‑learner isolation, fail‑closed auth, LLM retry/timeout/degrade, bounded loops. Evaluation scripts re‑run on 3.12 produce byte‑identical JSON results. DeepEval is used with a deterministic custom metric (no LLM‑judge metrics such as faithfulness were run). **Not run:** the GitHub Actions workflow, tests against Account 1's real DB/gateway (do not exist), Account 2 RAG.

## 12. Limitations / pending
- Model is moderate, single school/term, concurrent features, no IDs (possible row‑level leakage unquantifiable).
- Percentiles only valid if COGNEXA counters match xAPI definitions.
- Policy weights/thresholds are unvalidated design choices; rule validation is in‑sample.
- Missing: 5 workflows, 4 agents, DB tables/migrations, Celery tasks (not needed yet), real gateway/DB integration, LLM‑judge evaluation (DeepEval faithfulness etc. need the gateway), model‑based safety classifier (regex rules miss paraphrases).
- Study plan: weekly sessions only, no calendar/time‑of‑day; topics and availability must come from the caller.
- Model artifact is a pickle tied to sklearn 1.9.1: retrain via script, do not load untrusted joblib files.
- Branch is committed locally; **not pushed** (GitHub not linked in this session).
