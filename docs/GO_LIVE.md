# COGNEXA — Go Live Guide

Three things remain after the local, mock-mode verification: **(1)** run the full Docker stack, **(2)** connect real OpenAI + Qdrant, **(3)** push to GitHub and hand off. Each section is self-contained.

---

## 1. Full Docker Compose run

Prerequisite: Docker Desktop is installed and running (the whale icon says "Engine running").

```powershell
.\scripts\setup.ps1          # creates .env and generates JWT_SECRET_KEY
docker compose up --build    # first build takes a few minutes
```
(macOS/Linux/Git Bash: `bash scripts/setup.sh`.)

Checks once it is up:

| What | URL |
|---|---|
| App (Nginx → React) | http://localhost:5173 |
| API docs (Swagger) | http://localhost:8000/docs |
| Health | http://localhost:8000/health |
| Qdrant dashboard | http://localhost:6333/dashboard |

`docker compose ps` should show postgres, redis, qdrant, backend, celery_worker and frontend as running/healthy (`migrate` exits after finishing, that is expected). Logs: `docker compose logs -f backend celery_worker`. Reset everything: `docker compose down -v`.

## 2. Live OpenAI + Qdrant

### OpenAI
1. Go to https://platform.openai.com/api-keys → **Create new secret key** → copy it (shown once).
2. Make sure the account has billing/credit (https://platform.openai.com/settings/organization/billing).
3. In `.env`:
   ```env
   LLM_PROVIDER=openai
   OPENAI_API_KEY=sk-...
   OPENAI_GENERATION_MODEL=gpt-4.1-mini
   OPENAI_EMBEDDING_MODEL=text-embedding-3-small
   ```
   (Use `LLM_PROVIDER=mock` to run without any key.)

### Qdrant — option A: bundled Docker Qdrant (no keys)
Nothing to do. `docker compose` starts Qdrant and points the backend at `http://qdrant:6333`.

### Qdrant — option B: Qdrant Cloud (hosted)
1. https://cloud.qdrant.io → create a free cluster.
2. Copy the **Cluster URL** (e.g. `https://xxxx.region.cloud.qdrant.io:6333`) and create an **API key** under *Data Access Control*.
3. In `.env`:
   ```env
   QDRANT_CLOUD_URL=https://xxxx.region.cloud.qdrant.io:6333
   QDRANT_API_KEY=your-qdrant-key
   ```
   `docker-compose.yml` uses `QDRANT_CLOUD_URL` when it is set, otherwise the bundled Qdrant.

### Verify the keys
```powershell
pip install httpx qdrant-client
python backend/scripts/check_integrations.py
```
It tests chat generation, embeddings (and the vector dimension) and the Qdrant connection.

### Run the previously skipped Qdrant integration test
```powershell
cd backend
$env:COGNEXA_QDRANT_URL="http://localhost:6333"       # or your cloud URL
$env:COGNEXA_QDRANT_API_KEY=""                        # cloud key if needed
python -m pytest tests/rag/test_evaluation.py -k real_qdrant -v
```

## 3. GitHub push & team handoff

Repository: https://github.com/Avinashhh06/cognexa

```powershell
git status                                   # confirm .env is NOT listed (it is git-ignored)
git add -A
git commit -m "feat: dark 3D UI, go-live scripts and docs"
git remote add origin https://github.com/Avinashhh06/cognexa.git   # skip if already added
git push -u origin master
```
If GitHub already has a README/initial commit, the push is rejected. Either merge first
(`git pull origin master --allow-unrelated-histories`, resolve, push) or, if the remote only has the auto-generated files and you want your local copy to win, `git push -u origin master --force`.
GitHub asks you to sign in in the browser the first time (or use a Personal Access Token as the password).

Handoff checklist for teammates: clone, run `scripts/setup`, add their own `OPENAI_API_KEY`, `docker compose up --build`. **Never commit `.env` or real keys** — if a key leaks, revoke it immediately in the provider dashboard.
