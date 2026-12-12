# COGNEXA — Integration Decisions

1. **Core Backend Foundation**: Claude 1's FastAPI + SQLAlchemy 2.x + 43-table schema is preserved as the authoritative core. Added incremental Alembic migration `0002` for `engagement_snapshots` and `notifications`.
2. **Centralized Inference Gateway (`app/services/inference/`)**: All LLM calls (chat, structured outputs, tool calling) and embeddings flow through `get_gateway()` (`OpenAIInferenceGateway` or `MockInferenceGateway`). `RagInferenceAdapter` and `AgentLLMGatewayAdapter` bridge ID2 and ID3's async Protocols without duplicating clients.
3. **RAG Tenant Isolation (`app/services/documents.py`)**: Every document and retrieval query maps `institution_id` (or `user:<owner_id>` for personal docs) to Qdrant's required `tenant_id` filter. PostgreSQL remains the source of truth; Qdrant is rebuildable.
4. **Prompt Injection Defense (`app/agents/adapters.py`)**: Retrieved document passages are sanitized and wrapped as untrusted reference data before entering any LLM prompt.
5. **Assessment-Backed Mastery (`app/services/evaluations.py`)**: `MasteryRecord` is updated only from real evaluated submissions (`Evaluation` + `EvaluationFeedback`) via `track_progress()`, never from engagement counters or ML band predictions.
6. **Human-in-the-Loop Publishing (`app/services/ai_ops.py`)**: AI-generated curricula and assignments are created as `draft` and require teacher review (`POST /curricula/{id}/review`, `POST /assignments/{id}/review`) before approval/publishing.
7. **Frontend Token Security (`frontend/src/lib/api.ts`)**: Access tokens are stored strictly in memory (never `localStorage`), with single-retry refresh rotation on 401.
