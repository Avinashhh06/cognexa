# Adaptive Learning Engine

Code: `backend/app/adaptive_learning/` · config: `config/policy.yaml`, `config/recommendation_rules.yaml`. Deterministic: same input + same policy ⇒ same output. No LLM, no randomness.

## Data classes kept apart (every output field has `provenance`)
| Provenance | Meaning |
|---|---|
| `observed` | learner data / assessment evidence as received |
| `derived_deterministic` | rule/formula output (percentiles, risk, pace, recommendations) |
| `model_prediction` | xAPI band model estimate (`ModelEstimate`, always with caveat) |
| `llm_generated` | optional rewording, stored in separate fields (`llm_elaboration`) |
| `synthetic_demo` | fabricated persona (tests/demos only; rejected when `COGNEXA_ENV=production`) |
| `reference_dataset` | public xAPI benchmark rows (cohort statistics only; rejected as assessment evidence) |

## Pipeline
1. **Engagement profile** – each of 4 counters → mid‑rank percentile in the reference cohort; composite = weighted mean percentile (equal weights, policy); level low <33.3 / moderate / high ≥66.7; pattern (`passive_consumer`: high resource use, low hands/discussion; `low_all`; `communication_gap`; `balanced`).
2. **Risk** – weighted flags: absence Above‑7 (0.35), low composite ≤30th pct (0.25), low resource visits ≤25th (0.15), low participation (0.15), low announcements (0.10). Score normalised over *observable* indicators; <50 % weight observable ⇒ `unknown` (never guessed). Levels: elevated ≥0.30, high ≥0.55. Model P(L) ≥ 0.5 adds a note only.
3. **Pace** – high/elevated risk → `supported` (×0.75, 4 sessions/wk); low risk → `standard` (×1.0, 3); `accelerated` (×1.25) **only** if low risk, composite ≥66.7 **and** assessed topic mastery ≥0.85 from ≥1 topic with ≥3 attempts. Engagement alone can never accelerate.
4. **Difficulty / scaffolding** – difficulty (`foundational`/`core`/`extension`) from COGNEXA assessment evidence only (weakest topic, or the requested topic): <0.55 foundational, ≥0.85 extension. No evidence ⇒ `core` + `basis=default_pending_diagnostic`. Scaffolding (high/medium/low) comes from risk level.
5. **Recommendations** – rule catalogue in YAML (condition list over named metrics → action/rationale templates); each carries the learner's actual metric values as `evidence`. A rule on an unobserved metric cannot fire. Wording can be LLM‑elaborated later (see workflow) but the rule text is the source of truth.
6. **Progress tracking** (`mastery.py`) – per topic: recency‑weighted mean of graded score fractions (half‑life 21 d); status `insufficient_evidence` (1) / `emerging` (2) / `developing` (≥3) / `established` (≥5); trend from OLS slope over ≥4 attempts (±0.03/attempt). Evidence for another learner or reference rows raises.

All numbers in `policy.yaml` are **policy choices**, not learned facts; they are tunable and versioned (`policy_version` in every report). Validation of the risk rules against the reference data is in MODEL_EVALUATION.md (in‑sample).

## 7. Weekly study plan (`planner.py`)
Sessions = `suggested_sessions_per_week` (reduced if fewer available days are supplied; weekdays validated). Minutes per session from policy by pace (25/35/45). Activities are built from the recommendations via `planner.activity_for_code` in policy; descriptions are the rule `action` text. Topics: diagnostics for topics without usable evidence, targeted practice on the weakest assessed topic, extension on the strongest. Max 3 activities/session; overflow is reported in `assumptions`. No times of day, no invented topics or availability.

## Limits
Engagement ≠ mastery; reference percentiles are meaningful only if COGNEXA's LMS counters follow the same 0–100 definition as the xAPI tracker (to be agreed with Account 1); cohort is one school/term; policy weights are not clinically or pedagogically validated.
