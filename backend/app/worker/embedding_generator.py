from app.core.embeddings import EmbeddingsClient
from app.core.vector_store import VectorStoreClient


class EmbeddingGenerator:
    def __init__(self, embeddings_client: EmbeddingsClient, vector_store: VectorStoreClient):
        self.embeddings = embeddings_client
        self.vector_store = vector_store

    async def generate_for_repo(self, repo_id: str, profile: dict, metadata: dict) -> None:
        """Generate and upsert embeddings for a single repo across all namespaces."""
        # Delete old vectors first (for re-processing)
        self.vector_store.delete_by_repo(repo_id)

        # Identity embedding: summary + categories + technologies
        identity_text = self._build_identity_text(profile)
        identity_vectors = await self.embeddings.generate([identity_text])
        self.vector_store.upsert(
            vectors=[{"id": f"{repo_id}-identity", "values": identity_vectors[0], "metadata": metadata}],
            namespace="identity",
        )

        # Content embedding: raw content (README + code)
        content_text = profile.get("raw_content", "")[:8000]
        if content_text:
            content_vectors = await self.embeddings.generate([content_text])
            self.vector_store.upsert(
                vectors=[{"id": f"{repo_id}-content", "values": content_vectors[0], "metadata": metadata}],
                namespace="content",
            )

        # Integration embedding: capabilities + integration points + use cases
        integration_text = self._build_integration_text(profile)
        integration_vectors = await self.embeddings.generate([integration_text])
        self.vector_store.upsert(
            vectors=[{"id": f"{repo_id}-integration", "values": integration_vectors[0], "metadata": metadata}],
            namespace="integration",
        )

    def _build_identity_text(self, profile: dict) -> str:
        parts = [
            profile.get("summary", ""),
            "Categories: " + ", ".join(profile.get("categories", [])),
            "Technologies: " + ", ".join(profile.get("technologies", [])),
        ]
        return "\n".join(parts)

    def _build_integration_text(self, profile: dict) -> str:
        parts = [
            "Capabilities: " + ", ".join(profile.get("capabilities", [])),
            "Integration points: " + ", ".join(profile.get("integration_points", [])),
            "Use cases: " + ", ".join(profile.get("use_cases", [])),
        ]
        return "\n".join(parts)
