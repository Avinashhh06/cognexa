# COGNEXA — Environment Variables

| Variable | Default | Description |
|---|---|---|
| `ENVIRONMENT` | `development` | `development`, `test`, or `production` |
| `DATABASE_URL` | `postgresql+psycopg://cognexa:cognexa@localhost:5432/cognexa` | SQLAlchemy database URL |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis URL |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant vector DB URL |
| `QDRANT_API_KEY` | `""` | Optional Qdrant API key |
| `QDRANT_IN_MEMORY` | `false` | Use Qdrant `:memory:` mode (local dev/tests) |
| `UPLOAD_DIR` | `./data/uploads` | Local directory for uploaded document versions |
| `MAX_UPLOAD_BYTES` | `26214400` | Max document upload size (25 MB) |
| `RAG_EMBEDDING_DIMENSION` | `1536` | Embedding vector dimension |
| `JWT_SECRET_KEY` | *(required)* | >= 32 character secret for JWT signing |
| `LLM_PROVIDER` | `openai` | `openai` or `mock` |
| `OPENAI_API_KEY` | `""` | OpenAI API key (required when `LLM_PROVIDER=openai`) |
| `OPENAI_GENERATION_MODEL` | `gpt-4.1-mini` | Chat/structured output model |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model |
| `CELERY_BROKER_URL` | `redis://localhost:6379/1` | Celery broker URL |
| `CELERY_RESULT_BACKEND` | `redis://localhost:6379/2` | Celery result backend |
| `CELERY_TASK_ALWAYS_EAGER` | `false` | Run Celery tasks synchronously when `true` |
