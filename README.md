# COGNEXA — AI-Powered Adaptive Curriculum & Assignment Generator

**Tagline:** *Learn Smarter. Adapt Faster. Achieve More.*

COGNEXA is a multi-role adaptive education platform combining a FastAPI + PostgreSQL core, a hybrid dense+sparse Qdrant RAG engine, eight specialized LangGraph AI agents, a scikit-learn/xAPI-Edu-Data adaptive learning engine, and a React + TypeScript + Tailwind frontend.

---

> **Going live?** Follow [docs/GO_LIVE.md](docs/GO_LIVE.md) for Docker, OpenAI/Qdrant keys and the GitHub push.

## Quick Start (Windows PowerShell)

### Option 1: Full Docker Compose Stack

```powershell
Copy-Item .env.example .env
# Edit .env and set JWT_SECRET_KEY (>=32 chars) and optionally OPENAI_API_KEY (or LLM_PROVIDER=mock)
docker compose up --build
```

Services:
- **Frontend:** http://localhost:5173
- **Backend API & Swagger Docs:** http://localhost:8000/docs
- **Qdrant Dashboard:** http://localhost:6333/dashboard

### Option 2: Local Development (Without Docker)

#### 1. Backend
```powershell
cd backend
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# Run database migrations (PostgreSQL or local SQLite)
$env:DATABASE_URL="sqlite:///./cognexa_local.db"
$env:JWT_SECRET_KEY="dev-secret-key-dev-secret-key-0123456789"
$env:LLM_PROVIDER="mock"
$env:QDRANT_IN_MEMORY="true"
alembic upgrade head

# Start API server
uvicorn app.main:app --reload --port 8000
```

#### 2. Frontend (requires Node.js 20+)
```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

#### 3. Run Backend Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/core tests/rag tests/adaptive_learning tests/agents tests/test_full_integration.py -v
```

---

## Documentation Index

- [System Architecture](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Source Inventory (Phase 0 Audit)](docs/architecture/SOURCE_INVENTORY.md)
- [Integration Decisions](docs/integration/INTEGRATION_DECISIONS.md)
- [Environment Variables](docs/integration/ENVIRONMENT_VARIABLES.md)
- [Local Setup Guide](docs/LOCAL_SETUP.md)
- [Go Live: Docker, OpenAI, Qdrant, GitHub](docs/GO_LIVE.md)
- [Testing & Verification](docs/TESTING.md)
- [Security & Data Privacy](docs/SECURITY.md)
