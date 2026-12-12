# COGNEXA — Local Setup Guide (Windows)

## Prerequisites
- Python 3.12+
- Node.js 20+ (for frontend dev/build)
- Docker Desktop (optional, for full Postgres + Redis + Qdrant + Celery stack)

## 1. Backend Setup (PowerShell)
```powershell
cd backend
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

### Run with Local SQLite + Mock LLM + In-Memory Qdrant (No External Services Needed)
```powershell
$env:DATABASE_URL="sqlite:///./cognexa_local.db"
$env:JWT_SECRET_KEY="dev-secret-key-dev-secret-key-0123456789"
$env:LLM_PROVIDER="mock"
$env:QDRANT_IN_MEMORY="true"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Run with Real OpenAI + Qdrant + PostgreSQL
Set `LLM_PROVIDER=openai`, `OPENAI_API_KEY=sk-...`, `QDRANT_IN_MEMORY=false`, and `DATABASE_URL=postgresql+psycopg://...` in `backend/.env`, or run:
```powershell
docker compose up --build
```

## 2. Frontend Setup (PowerShell)
```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```
Open http://localhost:5173 in your browser.
