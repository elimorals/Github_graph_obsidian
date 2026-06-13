from app.core.llm import LLMClient
from app.core.embeddings import EmbeddingsClient
from app.core.vector_store import VectorStoreClient


class RelationBuilder:
    def __init__(
        self,
        llm_client: LLMClient,
        vector_store: VectorStoreClient,
        embeddings_client: EmbeddingsClient,
        min_similarity: float = 0.75,
        top_k: int = 20,
    ):
        self.llm = llm_client
        self.vector_store = vector_store
        self.embeddings = embeddings_client
        self.min_similarity = min_similarity
        self.top_k = top_k

    async def find_relations(self, repo_profile: dict) -> list[dict]:
        """Find and classify relations for a single repo against its nearest neighbors."""
        repo_id = repo_profile["repo_id"]

        # Build integration text and embed it
        integration_text = (
            "Capabilities: " + ", ".join(repo_profile.get("capabilities", [])) + "\n"
            "Integration points: " + ", ".join(repo_profile.get("integration_points", [])) + "\n"
            "Use cases: " + ", ".join(repo_profile.get("use_cases", []))
        )
        query_vector = (await self.embeddings.generate([integration_text]))[0]

        # Find nearest neighbors in integration namespace
        neighbors = self.vector_store.query(
            vector=query_vector,
            namespace="integration",
            top_k=self.top_k,
        )

        relations = []
        for neighbor in neighbors:
            neighbor_repo_id = neighbor["metadata"]["repo_id"]

            # Skip self
            if neighbor_repo_id == repo_id:
                continue

            # Skip below threshold
            if neighbor["score"] < self.min_similarity:
                continue

            # Classify the relation with LLM
            classification = await self.llm.classify_relation(
                repo_a={
                    "full_name": repo_profile["full_name"],
                    "summary": repo_profile.get("summary", ""),
                    "categories": repo_profile.get("categories", []),
                    "technologies": repo_profile.get("technologies", []),
                },
                repo_b={
                    "full_name": neighbor["metadata"]["full_name"],
                    "summary": neighbor["metadata"].get("summary", ""),
                    "categories": neighbor["metadata"].get("categories", []),
                    "technologies": neighbor["metadata"].get("technologies", []),
                },
            )

            relations.append({
                "repo_a_id": repo_id,
                "repo_b_id": neighbor_repo_id,
                "relation_type": classification["relation_type"],
                "strength": classification["strength"],
                "reasoning": classification["reasoning"],
            })

        return relations
