# COGNEXA — Security & Data Privacy

- **Password Hashing**: Argon2 via `pwdlib[argon2]`.
- **Authentication**: Short-lived JWT access tokens (15 min) + rotating refresh tokens (14 days) with server-side revocation and reuse-detection family invalidation.
- **Frontend Token Handling**: Access tokens are stored strictly in memory (never `localStorage`).
- **Authorization**: Server-side RBAC (`require_roles`) and institution/class-aware predicates (`app.services.access`, `SqlAccessPolicy`).
- **No Answer-Key Leakage**: Students never receive `is_correct`, `reference_answer`, `explanation`, or `rubric_criteria` on assignments.
- **RAG Tenant Isolation**: Every Qdrant upsert and query enforces `tenant_id` derived from authenticated institution membership or owner ID.
- **Prompt Injection Defense**: Retrieved document passages are sanitized and explicitly marked as untrusted reference data before entering LLM prompts.
- **Secret Redaction**: Structured JSON logger (`app/core/logging.py`) redacts passwords, tokens, API keys, and authorization headers.
