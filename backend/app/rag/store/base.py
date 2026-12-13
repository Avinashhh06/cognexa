"""Backend-agnostic vector store protocol for COGNEXA RAG."""
from __future__ import annotations

from typing import Any, Protocol, Sequence, runtime_checkable

from ..models import ChildChunk, EmbeddingRecord, ParentChunk


@runtime_checkable
class VectorStore(Protocol):
    """Contract implemented by QdrantIndex, MilvusIndex, and InMemoryVectorStore."""

    name: str

    def ensure_collection(self) -> None: ...

    def health(self) -> dict[str, Any]: ...

    def upsert_children(
        self,
        chunks: Sequence[ChildChunk],
        records: Sequence[EmbeddingRecord],
        sparse: Sequence[tuple[list[int], list[float]]],
        batch: int = 128,
    ) -> int: ...

    def upsert_parents(self, parents: Sequence[ParentChunk], batch: int = 64) -> int: ...

    def delete_document(
        self,
        tenant_id: str,
        document_id: str,
        keep_version: int | None = None,
        only_version: int | None = None,
    ) -> None: ...

    def search_dense(
        self, vector: Sequence[float], tenant_id: str, limit: int, **flt: Any
    ) -> list[tuple[ChildChunk, float]]: ...

    def search_sparse(
        self, indices: list[int], values: list[float], tenant_id: str, limit: int, **flt: Any
    ) -> list[tuple[ChildChunk, float]]: ...

    def fetch_dense(self, chunk_ids: Sequence[str], tenant_id: str) -> dict[str, list[float]]: ...

    def get_parents(self, parent_ids: Sequence[str], tenant_id: str) -> dict[str, ParentChunk]: ...

    def count(self, tenant_id: str, document_id: str | None = None) -> int: ...
