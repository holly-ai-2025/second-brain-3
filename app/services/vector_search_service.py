from __future__ import annotations

from typing import Any


class VectorSearchService:
    """Thin wrapper around Supabase RPC vector search functions.

    The backend does not generate embeddings by default. Callers provide a numeric
    embedding list. This keeps the backend deterministic and avoids forcing paid
    model calls into the hot path.
    """

    def __init__(self, supabase: Any, vector_dimension: int = 1536) -> None:
        self.supabase = supabase
        self.vector_dimension = vector_dimension

    def search_memories(self, *, query_embedding: list[float], match_count: int = 5) -> dict:
        self._validate_embedding(query_embedding)
        result = self.supabase.rpc("match_memories", {
            "query_embedding": query_embedding,
            "match_count": match_count,
        }).execute()
        return {"count": len(result.data or []), "matches": result.data or []}

    def search_session_memory_items(self, *, query_embedding: list[float], match_count: int = 5) -> dict:
        self._validate_embedding(query_embedding)
        result = self.supabase.rpc("match_session_memory_items", {
            "query_embedding": query_embedding,
            "match_count": match_count,
        }).execute()
        return {"count": len(result.data or []), "matches": result.data or []}

    def _validate_embedding(self, query_embedding: list[float]) -> None:
        if not isinstance(query_embedding, list) or not query_embedding:
            raise ValueError("query_embedding must be a non-empty list of floats.")
        if len(query_embedding) != self.vector_dimension:
            raise ValueError(f"query_embedding must have length {self.vector_dimension}.")
