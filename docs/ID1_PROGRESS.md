# ID1 Progress Checkpoint 1

Repository was **empty** at start. Greenfield build.

## Done (verified by execution)
- Project structure, reserved dirs `rag/ agents/ adaptive_learning/` (empty packages only).
- Settings, structured JSON logging w/ request id + secret redaction, error envelope, central handlers.
- 43-table SQLAlchemy 2.x schema + Alembic initial migration (see verification below).
- Auth: register/login/refresh(rotation+reuse detection)/logout/me, Argon2 hashing, RBAC, login rate limit, audit logs.
- Users, learner profile/progress/mastery(read), subjects, curricula (versioned, nested create), assignments (create/list/get/patch/publish/submit), submissions (get) with class/institution-aware access.
- Pytest suite: 40 tests passing on SQLite in-memory.
- Dockerfile, docker-compose.yml, .env.example, pinned requirements.
- Docs: INTEGRATION_CONTRACT, DATABASE_SCHEMA (generated), API_SPECIFICATION, this file.

## NOT verified (no tool in sandbox)
- PostgreSQL execution (no postgres binary): migration validated only as offline Postgres SQL render + real SQLite up/check/down.
- Redis (`/ready` redis check untested against real Redis), Docker build, `docker compose up`, Qdrant.

## Next exact tasks (in order)
1. `app/services/inference/` — gateway Protocol, OpenAI provider (structured outputs, tools, timeout, backoff, usage), mock provider + tests.
2. `POST /submissions/{id}/evaluate` + deterministic MCQ/true-false/multi-select auto-grader; `GET /learners/me/results`; evaluations/feedback persistence.
3. Documents: upload (size/mime limits, sha256, versioning), list/get, `POST /documents/{id}/ingest`, `ingestion_jobs`, Celery app + task + status/retry; `GET /ingestion-jobs/{id}`.
4. `AgentRunService` + `/ai/*` endpoints (async job + `GET /ai/runs/{id}`); teacher review/approve endpoint for curricula/assignments.
5. Study plan endpoints; admin endpoints (institutions, classes, enrollment, role assignment); seed script; remaining docs (`ID1_HANDOFF` finalization, LOCAL_SETUP).
6. Redis-backed rate limiter wiring; Celery service in compose; metrics hooks.
7. Final integration phase (§17) only after Accounts 2/3/4 branches exist — not started, cannot be done yet.
