# COGNEXA — Testing & Verification Report

## Executed Backend Tests (Python 3.12.10, `LLM_PROVIDER=mock`, `QDRANT_IN_MEMORY=true`)

Run command:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/core tests/rag tests/adaptive_learning tests/agents tests/test_full_integration.py -q
```

### Observed Results
- **Full Backend Pytest Suite** (`tests/core`, `tests/rag`, `tests/adaptive_learning`, `tests/agents`, `tests/test_full_integration.py`): **200 passed, 2 skipped** in 20.95s (the 2 skipped tests require an external Qdrant URL via `COGNEXA_QDRANT_URL` and optional `guardrails`/`deepeval` packages).
- **Alembic Migrations** (`0001_initial_schema` -> `0002_engagement_and_notifications` -> `downgrade base`): **Passed** (`0002 (head)`).
- **Frontend Build** (`tsc -b && vite build` on Node.js v24.19.0): **Passed** (`built in 8.28s`).
- **Frontend Tests** (`vitest run`): **3 passed** in `src/test/App.test.tsx` (route protection, login form validation, registration password validation).

### Scope & Separation of Mocked vs. External Services
- **Mocked / In-Memory**: Core API & DB tests run against SQLite in-memory; RAG tests run against `QdrantClient(":memory:")`; LLM/Embedding calls run against `MockInferenceGateway` (`LLM_PROVIDER=mock`).
- **Not Executed in This Environment**:
  - Live PostgreSQL, Redis, Qdrant server, and Docker Compose runtime (Docker Desktop is not installed locally).
  - Live OpenAI API calls (no API key configured).
