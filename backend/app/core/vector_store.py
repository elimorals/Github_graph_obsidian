"""Pinecone wrapper.

Note: the Pinecone SDK is synchronous. Long-running calls (upsert with thousands
of vectors, large queries) should be wrapped by the caller in `asyncio.to_thread`
so they don't block the event loop. Our callers are already async-aware.
"""

from pinecone import Index


class VectorStoreClient:
    def __init__(self, index: Index):
        self.index = index

    def upsert(self, vectors: list[dict], namespace: str) -> None:
        self.index.upsert(vectors=vectors, namespace=namespace)

    def query(
        self,
        vector: list[float],
        namespace: str,
        top_k: int = 20,
        filter: dict | None = None,
    ) -> list[dict]:
        result = self.index.query(
            vector=vector,
            namespace=namespace,
            top_k=top_k,
            filter=filter,
            include_metadata=True,
        )
        return [
            {"id": m.id, "score": m.score, "metadata": m.metadata}
            for m in result.matches
        ]

    def delete_by_repo(self, repo_id: str) -> None:
        for ns in ["identity", "content", "integration"]:
            self.index.delete(
                filter={"repo_id": repo_id},
                namespace=ns,
            )

    def describe_index_stats(self) -> dict:
        """Best-effort stats fetch used for boot-time dim validation. Returns
        an empty dict on failure so callers can degrade gracefully."""
        try:
            stats = self.index.describe_index_stats()
            # Pinecone v6 returns a model with `dimension` and `namespaces`.
            return {
                "dimension": getattr(stats, "dimension", None),
                "total_vector_count": getattr(stats, "total_vector_count", None),
                "namespaces": list(getattr(stats, "namespaces", {}) or {}),
            }
        except Exception:
            return {}
