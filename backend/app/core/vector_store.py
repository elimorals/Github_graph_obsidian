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
