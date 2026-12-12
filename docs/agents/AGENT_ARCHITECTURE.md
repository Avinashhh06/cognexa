# Agent Architecture (Account 3 scope)

Repo state when written: `feature/agentic-ai` = skeleton at `8348a93`; no Account 1 gateway/DB or Account 2 RAG code. Agents therefore depend on **Protocols** in `backend/app/agents/contracts.py` (LLMGateway, AccessPolicy, LearnerSnapshotRepository, AssessmentEvidenceRepository, RAGClient). No LLM client or API key exists in this code.

| Agent | Status | File | Responsibility |
|---|---|---|---|
| Learner Profiler | **implemented** | `agents/learner_profiler.py` | snapshot + evidence → deterministic `AdaptiveReport` (+ model estimate when all inputs observed) |
| Quality & Safety | **implemented** (rule‑based) | `agents/quality_safety.py` | validates report invariants and LLM elaborations (see below) |
| Learning Analytics | partial | `adaptive_learning/engine.py`, `mastery.py` | deterministic analytics are in the engine; no separate agent wrapper |
| Study Planner | **implemented** (deterministic) | `agents/study_planner.py`, `adaptive_learning/planner.py` | pace + recommendations → weekly sessions; activity text comes from the rule catalogue; days only if caller supplies availability |
| Curriculum Planner, Assignment Generator, Assessment Evaluator, AI Tutor | **not implemented** | – | need Account 1 curriculum/assessment schemas and Account 2 RAG contract |

## Safety checks (`quality_safety.py`)
Elaboration must: reference only existing recommendation codes; be ≤400 chars; contain no sensitive attributes (gender, nationality…); no outcome predictions ("will fail"); no mastery claims without assessment evidence; no labelling language; no learner id / other learner ids; no numbers absent from the evidence. Report must: not claim evidence‑based difficulty/acceleration/topic recommendations without evidence.
Regex checks are a minimum, **not** a complete guardrail (paraphrases slip through). They are exposed through a Guardrails AI validator (`agents/guardrails_validators.py`, fails closed without report metadata) and exercised with a deterministic DeepEval metric in `tests/agents/test_guardrails_deepeval.py`. No hub validators or LLM‑judge metrics are used. Both libraries are dev/CI dependencies pending team agreement.

## Principles
Deterministic first, LLM optional and last; LLM output never overwrites rule fields; every failure path degrades to the deterministic result; access check before any data load (fail closed); data minimisation in prompts (no ids/demographics).
