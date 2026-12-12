# COGNEXA — Source Inventory & Phase 0 Audit

## 1. Repository & Deliverables Overview

| Source | Origin | Format | Contents | Status at Audit |
|---|---|---|---|---|
| **Deliverable 1** (`_incoming/files(1).zip`) | Claude Account 1 (Core Backend) | `cognexa-checkpoint1.tar.gz` + 4 root docs | FastAPI core, 43-table SQLAlchemy 2.x schema, Alembic `0001_initial_schema`, Auth/RBAC, Curricula, Assignments, Submissions, 40 core tests, Docker Compose | **Foundation** — 40 tests passing on SQLite; inference gateway, evaluation, documents, AI ops, admin CRUD, Celery pending |
| **Deliverable 2** (`_incoming/cognexa-rag-complete.zip`) | Claude Account 2 (RAG Engine) | Zip archive (`backend/app/rag/`, `tests/rag/`, `scripts/rag/`, `docs/`) | 8-format parsers, structure-aware parent-child chunking, embedding engine, Qdrant dense+sparse hybrid store, RRF/MMR/reranker, citations, evaluation, 83 tests | **Standalone** — built against proposed `interfaces.py` (`async` Protocols); not yet wired to Account 1 DB/Gateway |
| **Deliverable 3** (`_incoming/cognexa-agentic-ai-full.patch`) | Claude Account 3 (Agentic AI & Adaptive Learning) | 2-commit Git patch (`feature/agentic-ai`) | `xAPI-Edu-Data.csv` (480 rows), EDA, preprocessing, LogisticRegression baseline, deterministic adaptive engine, Study Planner, Learner Profiler + Quality & Safety agents, LangGraph adaptive workflow, router factory, 96 tests | **Standalone** — built against proposed `contracts.py`; 5 of 6 workflows & 4+ agents pending |
| **Deliverable 4** (Not supplied) | Claude Account 4 (Frontend) | N/A | React + TypeScript + Vite + Tailwind + shadcn/ui + React Router + TanStack Query + RHF + Zod + Recharts + Framer Motion | **Missing** — to be built from scratch under `frontend/` |

---

## 2. Module-by-Module Inventory & Integration Decisions

### 2.1 Core Backend (`backend/app/`) — Owner: Account 1 (Foundation)

| Module / Path | Origin | Status | Integration Decision |
|---|---|---|---|
| `app/main.py`, `app/core/*`, `app/config/*` | ID1 | Live | **Keep as authoritative core.** Wire new v1 routers (`documents`, `ai`, `adaptive`, `study_plans`, `admin`, `evaluations`). |
| `app/database/*`, `alembic/` | ID1 | Live | **Keep as authoritative core.** Add incremental Alembic revision `0002` only if new columns/tables are needed (e.g., `engagement_snapshots`). |
| `app/models/*` (43 tables) | ID1 | Live | **Keep.** Already defines `users`, `institutions`, `school_classes`, `class_enrollments`, `learner_profiles`, `subjects`, `curricula`, `curriculum_versions`, `chapters`, `topics`, `learning_outcomes`, `assignments`, `assignment_questions`, `question_options`, `answer_keys`, `rubrics`, `submissions`, `submission_answers`, `evaluations`, `evaluation_feedback`, `mastery_records`, `learning_recommendations`, `study_plans`, `study_plan_items`, `documents`, `document_versions`, `document_chunks`, `ingestion_jobs`, `agent_runs`, `agent_events`, `tutor_sessions`, `tutor_messages`, `teacher_reviews`, `audit_logs`, `refresh_tokens`, etc. |
| `app/security/*` | ID1 | Live | **Keep.** Argon2 password hashing (`pwdlib`), JWT access + rotating refresh tokens with reuse detection, RBAC `require_roles`, rate limiter (upgrade with Redis option). |
| `app/services/auth.py`, `access.py`, `audit.py`, `bootstrap.py`, `curriculum.py`, `assignments.py` | ID1 | Live | **Keep & extend.** Add `evaluation.py`, `documents.py`, `study_plan.py`, `admin.py`, `ai_ops.py`, `notifications.py`, `inference/`. |
| `app/services/inference/` | Missing (ID1 Planned §8) | **Missing** | **Implement** centralized `InferenceGateway` supporting OpenAI (chat, structured outputs, tool calling, embeddings) + deterministic `MockInferenceGateway` (`LLM_PROVIDER=mock`), with exponential backoff, timeout, token usage tracking, and async adapters for ID2/ID3. |
| `app/services/tasks.py` / `celery_app.py` | Missing (ID1 Planned) | **Missing** | **Implement** Celery app + document ingestion task + async AI workflow tasks, with sync fallback for local/test runs without Redis worker. |

### 2.2 RAG Engine (`backend/app/rag/`) — Owner: Account 2

| Module / Path | Origin | Status | Integration Decision |
|---|---|---|---|
| `app/rag/parsing/*` (8 formats) | ID2 | Complete | **Integrate directly.** PDF, DOCX, PPTX, TXT, MD, HTML, CSV, XLSX. |
| `app/rag/chunking/chunker.py` | ID2 | Complete | **Integrate directly.** Structure-aware parent-child chunking. |
| `app/rag/embedding.py`, `sparse.py`, `tokens.py` | ID2 | Complete | **Integrate.** Bridge `RagInferenceAdapter` to core `InferenceGateway`. |
| `app/rag/store/qdrant_store.py` | ID2 | Complete | **Integrate.** Support both Qdrant server (`QDRANT_URL`) and local in-memory mode for tests/dev. Enforce `tenant_id` (mapped to `institution_id` or `"global"`). |
| `app/rag/retrieval/*`, `citations.py`, `service.py` | ID2 | Complete | **Integrate.** Add `SqlDocumentRepository` implementing ID2's `DocumentRepository` against ID1's `documents`, `document_versions`, `document_chunks`, and `ingestion_jobs` tables. |
| `app/rag/evaluation/*` | ID2 | Complete | **Integrate.** Keep retrieval metrics and RAGAS runner. |

### 2.3 Adaptive Learning & Agentic AI (`backend/app/adaptive_learning/`, `backend/app/agents/`) — Owner: Account 3

| Module / Path | Origin | Status | Integration Decision |
|---|---|---|---|
| `app/adaptive_learning/{dataset,preprocessing,reference,schemas,engine,mastery,predictor,planner}.py` | ID3 | Complete | **Integrate directly.** Preserve `xAPI-Edu-Data.csv` and precomputed artifacts under `backend/data/xapi_edu/`. |
| `app/agents/{contracts,quality_safety,learner_profiler,study_planner,guardrails_validators}.py` | ID3 | Partial (2 of 8 agents) | **Integrate & complete.** Add remaining 6 agents: `CurriculumPlannerAgent`, `AssignmentGeneratorAgent`, `AssessmentEvaluatorAgent`, `AITutorAgent`, `LearningAnalyticsAgent`, plus full `StudyPlannerAgent` integration. |
| `app/agents/workflows/adaptive_learning_workflow.py` | ID3 | Partial (1 of 6 workflows) | **Integrate & complete.** Add remaining 5 LangGraph workflows: `learner_onboarding`, `curriculum_generation`, `assignment_generation`, `assessment_evaluation`, `ai_tutoring`. |
| `app/api/adaptive_learning.py` | ID3 | Standalone router factory | **Reconcile.** Mount under `/api/v1/learners` / `/api/v1/adaptive` using ID1's `CurrentUser`, `DbSession`, `app.services.access`, and real DB repositories (`LearnerSnapshotRepository`, `AssessmentEvidenceRepository`). |

### 2.4 Frontend (`frontend/`) — Owner: Account 4 (Missing)

| Module / Path | Origin | Status | Integration Decision |
|---|---|---|---|
| `frontend/` | Not supplied | **Missing** | **Build from scratch** with React 18+, TypeScript, Vite, Tailwind CSS, shadcn/ui-style components, React Router, TanStack Query, React Hook Form + Zod, Recharts, Framer Motion. All 4 role portals connected to `/api/v1/*`. |

---

## 3. Conflict & Compatibility Report

1. **Sync vs. Async Interfaces**:
   - ID1 uses synchronous SQLAlchemy (`Session`) and synchronous `InferenceGateway` signatures in `INTEGRATION_CONTRACT.md` §8.
   - ID2 (`RagService`, `InferenceGateway.embed`, `DocumentRepository`) and ID3 (`LLMGateway`, `AccessPolicy`, `LearnerSnapshotRepository`, `AssessmentEvidenceRepository`, `RAGClient`, LangGraph `ainvoke`) are `async`.
   - **Resolution**: `InferenceGateway` provides both sync methods (`generate`, `generate_structured`, `generate_with_tools`, `embed`) and async methods (`agenerate`, `agenerate_structured`, `aembed`). `RagInferenceAdapter` and `AgentGatewayAdapter` expose the exact `Protocol` signatures expected by ID2 and ID3 without modifying their internal logic.
2. **Tenant / Institution ID**:
   - ID1 models `Document.institution_id: UUID | None` and `User` memberships in `Institution`.
   - ID2 requires non-empty `tenant_id: str` on every `DocumentMetadata` and `RetrievalQuery`.
   - **Resolution**: Map `tenant_id = str(institution_id)` when present, or `"global"` / `f"user:{owner_id}"` for unaffiliated personal documents, ensuring strict tenant isolation in Qdrant filters.
3. **Requirements & Dependency Collisions**:
   - ID1 (`requirements.txt`), ID2 (`requirements-rag.txt`), and ID3 (patch `requirements.txt` & `requirements-dev.txt`) all define overlapping packages (`pydantic`, `fastapi`, `pytest`, `httpx`) with minor patch version differences (`pydantic 2.14.4` vs `2.13.5`).
   - **Resolution**: Merge into a single authoritative `backend/requirements.txt` and `backend/requirements-dev.txt` (compatible with Python 3.12 and `pydantic==2.14.4`).
4. **Test Fixture Collisions (`backend/tests/conftest.py`)**:
   - ID1 has SQLite in-memory FastAPI `client`, `db`, `teacher_h`, `student_h` fixtures.
   - ID3's patch modifies `backend/tests/conftest.py` (adding `sys.path` / minor helper).
   - **Resolution**: Preserve ID1's `conftest.py` and merge ID3's path/fixture additions cleanly.
5. **Missing Database Table for Engagement Snapshots**:
   - ID1 has `learner_profiles`, `mastery_records`, `learning_recommendations`, `study_plans`, but no dedicated table for `xAPI`-normalized engagement snapshots (`raised_hands`, `visited_resources`, `announcements_viewed`, `discussion_participation`, `absence_band`).
   - **Resolution**: Add `engagement_snapshots` table (plus `notifications` table if needed) via incremental Alembic migration `0002_engagement_and_notifications.py`.
