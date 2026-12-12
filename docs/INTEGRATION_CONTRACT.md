# COGNEXA Integration Contract (v0.1 — checkpoint 1)

Owner: Account 1 (core). Accounts 2 (RAG), 3 (agents), 4 (frontend) implement against this without guessing.
Status legend: **[LIVE]** implemented+tested · **[PLANNED]** interface fixed, implementation pending in core.

## 1. Runtime & dependencies
- Python **3.12**. Single backend dependency file: `backend/requirements.txt` (pinned). Dev: `requirements-dev.txt`.
- Other accounts add deps by PR to `requirements.txt` (append only, pinned, justify in PR). Do not create competing requirement files.
- Frontend: own `package.json`; talks to backend only via HTTP `/api/v1`.

## 2. Packages & imports
- Backend root is `backend/`; always import as `app.<pkg>...` (run from `backend/`).
- Ownership: core owns `core, api, database, models, schemas, repositories, services, security, config, main.py, alembic`.
  - Account 2 owns `app/rag/` + `tests/rag/`. Account 3 owns `app/agents/` + `tests/agents/`. Account 4 owns `adaptive_learning` UI-side data needs → `app/adaptive_learning/` + `tests/adaptive_learning/`; frontend dir `frontend/`.
- Never edit another owner's directory. Need a model/schema/endpoint change → request via PR against core; do not duplicate.
- Alembic: only core adds revisions. Need a table/column → ask core (revision ids are sequential `000N`).

## 3. Database session interface [LIVE]
- `from app.database import get_db` — FastAPI dependency; **one transaction per request**: commit on success, rollback on any exception.
- Outside HTTP (Celery, scripts): `from app.database.session import get_session_factory`; `with get_session_factory()() as db: ...; db.commit()`. Commit explicitly.
- Sync SQLAlchemy 2.x (`Session`). Do not create your own engine.
- Agents/RAG **must not** run raw SQL. Access data through `app.services.*` / `app.repositories.*` only.

## 4. SQLAlchemy conventions [LIVE]
- Declarative `Base` from `app.database.base`; mixins `UUIDMixin` (uuid4 PK), `TimestampMixin`. Naming convention for constraints is fixed (Alembic-stable).
- `Mapped[...]`/`mapped_column` typing. JSON → `JsonType` (JSONB on Postgres). Enums stored as strings; values in `app/models/enums.py`.
- New models must be imported in `app/models/__init__.py`.
- 43 tables — see `DATABASE_SCHEMA.md`.

## 5. Pydantic conventions [LIVE]
- Pydantic v2. Requests inherit `RequestModel` (`extra="forbid"`, strips strings). Responses inherit `ResponseModel` (`from_attributes=True`).
- Shared domain schemas live in `app/schemas/`. Agents should produce `QuestionSchema`, `CurriculumCreate`, `AssignmentCreate` (structured output) — these are the canonical generation targets. Do not redefine them.
- Field optionality is as declared in the schema; `id`, `created_*`, `status`, `created_by/owner_id` are server-set and immutable.

## 6. Errors [LIVE]
All errors: `{"error": {"code", "message", "details", "request_id"}}`.
Codes: `validation_error`(422) `unauthenticated`(401) `forbidden`(403) `not_found`(404) `conflict`(409) `rate_limited`(429) `upstream_error`(502) `internal_error`(500) `http_error`(other).
Raise `app.core.errors.AppError` subclasses from services; never `HTTPException` inside services. Response header `X-Request-ID` echoes/creates the id.
Resources the caller may not see return **404** (no existence leak).

## 7. Auth dependencies [LIVE]
- `from app.security.deps import CurrentUser, DbSession, require_roles, has_role`.
- `Depends(require_roles(RoleName.TEACHER, ...))` — platform_admin always passes. Roles: `student, teacher, institution_admin, platform_admin`.
- Bearer JWT. Access TTL 15 min; refresh 14 days, rotated, server-side revocable; refresh-reuse revokes the whole family. Logout = `POST /auth/logout`.
- Frontend: store access token in memory, refresh on 401 once via `/auth/refresh`; send `Authorization: Bearer <access>`.
- Authorization predicates: `app.services.access` (institution/class aware). Add new rules there.

## 8. OpenAI inference gateway [PLANNED — next checkpoint, `app/services/inference/`]
Fixed interface (sync + async variants will share it):
```python
class InferenceGateway(Protocol):
    def generate(self, messages: list[Message], *, model: str | None = None, temperature: float = 0.2) -> GenerationResult: ...
    def generate_structured(self, messages: list[Message], schema: type[T], *, model: str | None = None) -> StructuredResult[T]: ...
    def generate_with_tools(self, messages, tools: list[ToolSpec], *, tool_executor) -> GenerationResult: ...
    def embed(self, texts: list[str]) -> EmbeddingResult: ...   # shared by RAG
# Result types carry: output, model, prompt_tokens, completion_tokens, request_id
get_gateway() -> InferenceGateway   # honours LLM_PROVIDER=openai|mock
```
Env: `OPENAI_API_KEY, OPENAI_GENERATION_MODEL, OPENAI_EMBEDDING_MODEL, LLM_PROVIDER`. Timeouts+retries(exp backoff)+usage tracking inside gateway. Tests use `LLM_PROVIDER=mock`.

## 9. RAG service interface expected from Account 2 [PLANNED]
`app/rag/interface.py`:
```python
class RagService(Protocol):
    def ingest(self, document_version_id: UUID) -> IngestResult: ...        # parse→chunk→embed→upsert Qdrant; writes document_chunks rows via DocumentRepository
    def retrieve(self, query: str, *, subject_id: UUID | None, document_ids: list[UUID] | None, top_k: int = 5) -> list[RetrievedChunk]: ...
    def delete_document(self, document_id: UUID) -> None: ...
# RetrievedChunk: chunk_id (document_chunks.id), document_id, text, score, page_number | None
```
Core calls `ingest` from a Celery task and updates `ingestion_jobs`. Qdrant point id = `document_chunks.vector_id`. Payload must carry `document_id, version_id, chunk_id, institution_id, subject_id` for access filtering. Retrieval **must** filter by institution.

## 10. Agent service interface expected from Account 3 [PLANNED]
`app/agents/interface.py`:
```python
class AgentService(Protocol):
    def generate_curriculum(self, req: CurriculumGenerationRequest, ctx: AgentContext) -> CurriculumCreate: ...
    def generate_assignment(self, req: AssignmentGenerationRequest, ctx: AgentContext) -> AssignmentCreate: ...
    def evaluate_submission(self, submission_id: UUID, ctx: AgentContext) -> EvaluationResult: ...   # subjective answers only; MCQ auto-graded by core
    def tutor_reply(self, req: TutorMessageRequest, ctx: AgentContext) -> TutorMessageResponse: ...
```
`AgentContext` = `{db: Session, user: User, gateway: InferenceGateway, rag: RagService, run_id: UUID}`. Agents persist results **only** through core services (`CurriculumService`, `AssignmentService`, …), and log steps to `agent_runs/agent_events` via `AgentRunService` (core, planned). Generated artifacts are created as `draft`/`in_review` and require teacher approval (`teacher_reviews`).

## 11. API conventions (Account 4) [LIVE]
- Base `/api/v1`; JSON; snake_case; UUID strings; ISO-8601 UTC datetimes. OpenAPI at `/docs`, `/openapi.json`.
- Lists currently return bare arrays (pagination arrives with `limit/offset` query params — additive, non-breaking).
- Students never receive `is_correct`, `reference_answer`, `explanation`, `rubric_criteria` (server-enforced).
- CORS origins from `CORS_ALLOW_ORIGINS`. Health: `/health`, readiness `/ready` (DB+Redis).

## 12. Environment variables
See `.env.example` (authoritative). `JWT_SECRET_KEY` (≥32 chars) is mandatory; app refuses to start without it.

## 13. Testing
```bash
cd backend && pip install -r requirements-dev.txt
pytest                       # all tests (SQLite in-memory; no services needed)
pytest tests/core            # core only
```
Each owner puts tests under `backend/tests/<area>/`. Shared fixtures: `backend/tests/conftest.py` (client, db, teacher_h, student_h, ...). Never point tests at a real database.
