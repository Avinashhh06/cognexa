"""COGNEXA environment-based configuration."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_name: str = "COGNEXA"
    app_tagline: str = "Learn Smarter. Adapt Faster. Achieve More."
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    log_json: bool = True

    database_url: str = "postgresql+psycopg://cognexa:cognexa@localhost:5432/cognexa"
    redis_url: str = "redis://localhost:6379/0"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_in_memory: bool = False
    vector_store_backend: str = "qdrant"  # qdrant | milvus | memory
    milvus_uri: str = ""
    milvus_token: str = ""
    rag_sparse_strategy: str = "hashed_ip"  # hashed_ip | none

    upload_dir: str = "./data/uploads"
    max_upload_bytes: int = 25 * 1024 * 1024
    rag_embedding_dimension: int = 1536

    celery_task_always_eager: bool = False

    jwt_secret_key: str = Field(default="", description="REQUIRED. >=32 chars.")
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 14

    cors_allow_origins: str = "http://localhost:3000,http://localhost:5173"
    allow_self_register_teacher: bool = False
    rate_limit_login_per_minute: int = 10

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_generation_model: str = "gpt-4.1-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_timeout_seconds: float = 60.0
    openai_max_retries: int = 4
    llm_provider: str = "openai"  # openai | mock

    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_allow_origins.split(",") if o.strip()]

    def validate_for_runtime(self) -> None:
        if len(self.jwt_secret_key) < 32:
            raise RuntimeError("JWT_SECRET_KEY must be set to at least 32 characters.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
