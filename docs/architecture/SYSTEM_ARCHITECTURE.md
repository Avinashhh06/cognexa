# COGNEXA — System Architecture

COGNEXA integrates four major subsystems into a cohesive, locally runnable adaptive learning platform:

1. **Core Backend (`backend/app/`)**:
   - FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic (45 tables across `0001_initial_schema` and `0002_engagement_and_notifications`).
   - Argon2 password hashing (`pwdlib`), JWT access + rotating refresh tokens with reuse detection, RBAC (`student`, `teacher`, `institution_admin`, `platform_admin`), institution/class-aware access predicates, structured JSON logging with secret redaction.
2. **Centralized Inference Gateway (`backend/app/services/inference/`)**:
   - Single `InferenceGateway` protocol (sync + async) with `OpenAIInferenceGateway` (chat, structured outputs, tool calling, embeddings, retries with exponential backoff) and `MockInferenceGateway` (`LLM_PROVIDER=mock`).
3. **Hybrid RAG Engine (`backend/app/rag/` + `backend/app/services/documents.py`)**:
   - 8-format document parsing (PDF, DOCX, PPTX, TXT, MD, HTML, CSV, XLSX), structure-aware parent-child chunking, Qdrant dense + sparse retrieval with RRF fusion, deduplication, optional MMR, reranking, parent expansion, citation validation, and no-answer refusal.
   - PostgreSQL (`documents`, `document_versions`, `document_chunks`, `ingestion_jobs`) is the source of truth; Qdrant is the rebuildable vector index with mandatory `tenant_id` isolation.
4. **Adaptive Learning & Agentic AI (`backend/app/adaptive_learning/`, `backend/app/agents/`)**:
   - Deterministic adaptive engine + `xAPI-Edu-Data` reference cohort + LogisticRegression performance band advisor (clearly separated from assessment-backed topic mastery).
   - Eight specialized agents (`LearnerProfilerAgent`, `CurriculumPlannerAgent`, `AssignmentGeneratorAgent`, `AssessmentEvaluatorAgent`, `AITutorAgent`, `LearningAnalyticsAgent`, `StudyPlannerAgent`, `QualitySafetyAgent`) orchestrated via six LangGraph workflows.
5. **Frontend (`frontend/`)**:
   - React 18 + TypeScript + Vite + Tailwind CSS + React Router + TanStack Query + React Hook Form + Zod + Recharts + Framer Motion, with four role-based portals.
