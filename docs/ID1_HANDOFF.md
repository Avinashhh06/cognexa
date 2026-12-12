# ID1 Handoff — Checkpoint 1 (partial; foundation)

> Not the final handoff. Sections marked PENDING are not implemented. Nothing here claims Postgres/Redis/Docker execution.

1. **Completed**: see ID1_PROGRESS.md "Done".
2. **Directory ownership**: INTEGRATION_CONTRACT §2.
3. **Schema & migration**: `docs/DATABASE_SCHEMA.md`; `cd backend && DATABASE_URL=postgresql+psycopg://... alembic upgrade head`.
4. **Endpoints/payloads**: `docs/API_SPECIFICATION.md` + live `/docs`.
5. **Schemas for other teams**: `app/schemas/{auth,learner,curriculum,assignment}.py` — generation targets: `CurriculumCreate`, `AssignmentCreate`, `QuestionSchema`. Pending: Evaluation/StudyPlan/Document/AgentRun/Tutor schemas.
6. **Inference gateway**: PENDING; interface fixed in INTEGRATION_CONTRACT §8.
7. **Env vars**: `.env.example`.
8. **Install**: `cd backend && python3.12 -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt`
9. **Tests**: `cd backend && pytest` → actual last run: `40 passed in 17.07s` (SQLite in-memory; run in this sandbox, Python 3.12.3).
10. **Known limitations**: no evaluate/documents/AI/study-plan endpoints; no Celery; Redis limiter not wired (in-memory fallback, per-process); no admin CRUD for institutions/classes (models + access rules exist); lists unpaginated; Postgres/Docker unverified.
11. **Integration instructions**: Account 2 → implement §9 in `app/rag/`; Account 3 → §10 in `app/agents/`; Account 4 → §11 + API_SPECIFICATION (`/docs` for exact payloads). Use `LLM_PROVIDER=mock` for tests.
