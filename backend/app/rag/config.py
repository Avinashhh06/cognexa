"""RAG configuration (PROPOSED: plain Pydantic model; wire to Account 1 settings later)."""
from typing import Literal

from pydantic import BaseModel, Field


class ChunkingConfig(BaseModel):
    strategy: Literal["structure_aware", "recursive", "token"] = "structure_aware"
    # Starting benchmarks only. Tune on real COGNEXA documents.
    parent_min_tokens: int = Field(600, gt=0)
    parent_max_tokens: int = Field(1200, gt=0)
    child_max_tokens: int = Field(350, gt=0)
    child_overlap_tokens: int = Field(40, ge=0)
    table_rows_per_block: int = Field(50, gt=0)


class ParsingConfig(BaseModel):
    max_file_bytes: int = 50 * 1024 * 1024
    ocr_enabled: bool = False  # needs Tesseract; failure becomes a warning
    html_strip_tags: tuple[str, ...] = ("script", "style", "nav", "header", "footer", "aside", "form", "noscript")
    table_block_rows: int = 50


class EmbeddingConfig(BaseModel):
    model: str = "text-embedding-3-small"
    dimension: int = 1536
    batch_size: int = 64
    max_tokens_per_batch: int = 100_000
    max_retries: int = 5
    base_delay_s: float = 0.5
    max_delay_s: float = 30.0
    timeout_s: float = 60.0
    concurrency: int = 2


class RetrievalConfig(BaseModel):
    top_k: int = 20
    rrf_k: int = 60
    rerank_top_n: int = 8
    rerank_threshold: float | None = None
    mmr_lambda: float = Field(0.7, ge=0, le=1)
    context_token_budget: int = 3000
    min_evidence_score: float = 0.0
    dedup_jaccard: float = 0.85
    sparse_strategy: Literal["hashed_ip", "none"] = "hashed_ip"


class RagConfig(BaseModel):
    parsing: ParsingConfig = ParsingConfig()
    chunking: ChunkingConfig = ChunkingConfig()
    embedding: EmbeddingConfig = EmbeddingConfig()
    retrieval: RetrievalConfig = RetrievalConfig()
