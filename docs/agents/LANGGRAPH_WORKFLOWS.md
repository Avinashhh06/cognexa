# LangGraph Workflows

LangGraph 1.3.0 (installed in dev environment). Typed state: `AdaptiveState` (TypedDict). Code: `backend/app/agents/workflows/adaptive_learning_workflow.py`.

## Implemented: Adaptive learning
```
START → authorize ─(forbidden)→ END
          └→ load_snapshot ─(not_found / mismatch)→ END
               └→ load_evidence → profile ─(invalid_report)→ END
                                     ├─(use_llm && gateway)→ elaborate → safety ─(violations & attempts<max)→ elaborate
                                     │                                        └→ finalize → END
                                     └─(else)→ finalize → END
```
- **Auth**: `AccessPolicy.can_view_learner(requester, learner)` first; exceptions ⇒ forbidden (fail closed); no data is loaded before it passes.
- **Isolation**: snapshot `learner_id` must equal request; evidence rows for other learners are dropped, and `track_progress` raises if any slip through.
- **Loop control**: `max_llm_attempts` (default 2) + LangGraph `recursion_limit=25`. Rejected output is fed back once as violations; after the cap the workflow returns `status="degraded"` with the deterministic report and a warning.
- **Timeouts**: `repo_timeout_s` (10 s) on repository/policy calls, `llm_timeout_s` (20 s) passed to the gateway. LLM exceptions are caught and counted as attempts.
- **Output**: `AdaptiveState.report` is an `AdaptiveReport`; `status ∈ ok|degraded|forbidden|not_found|invalid_report`.

## HTTP surface
`backend/app/api/adaptive_learning.py` wraps this workflow (see ID3_HANDOFF §7). Requester identity is injected from Account 1's auth, never read from query/body.

## Not implemented (pending Account 1/2 contracts)
Learner onboarding, adaptive curriculum generation, assignment generation, assessment evaluation, AI tutoring. Proposed reuse: same `authorize → load → deterministic core → optional LLM → safety` skeleton; RAG via `RAGClient` for generation/tutoring.
