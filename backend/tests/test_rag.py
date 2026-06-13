from app.core.rag import RAGPipeline


class _FakeEmbeddings:
    pass


class _FakeVectorStore:
    pass


def make_match(repo_id: str, full_name: str, score: float = 0.9) -> dict:
    return {
        "id": f"{repo_id}-identity",
        "score": score,
        "metadata": {
            "repo_id": repo_id,
            "full_name": full_name,
            "language": "Python",
            "categories": ["AI/ML", "LLM"],
            "technologies": ["FastAPI"],
        },
    }


def test_format_context_dedupes_by_repo_id() -> None:
    rag = RAGPipeline(_FakeEmbeddings(), _FakeVectorStore())  # type: ignore[arg-type]
    matches = [
        make_match("a", "owner/one", score=0.95),
        make_match("a", "owner/one", score=0.90),  # duplicate
        make_match("b", "owner/two", score=0.80),
    ]
    out = rag.format_context(matches)
    # Each unique repo appears exactly once
    assert out.count("owner/one") == 1
    assert out.count("owner/two") == 1


def test_format_context_respects_max_repos() -> None:
    rag = RAGPipeline(_FakeEmbeddings(), _FakeVectorStore())  # type: ignore[arg-type]
    matches = [make_match(f"r{i}", f"u/r{i}") for i in range(20)]
    out = rag.format_context(matches, max_repos=5)
    assert out.count("u/r") == 5


def test_format_context_empty() -> None:
    rag = RAGPipeline(_FakeEmbeddings(), _FakeVectorStore())  # type: ignore[arg-type]
    assert rag.format_context([]) == "No relevant repositories found."


def test_repo_ids_preserves_rank_order() -> None:
    rag = RAGPipeline(_FakeEmbeddings(), _FakeVectorStore())  # type: ignore[arg-type]
    matches = [
        make_match("b", "u/b"),
        make_match("a", "u/a"),
        make_match("b", "u/b"),  # dup, should not appear again
        make_match("c", "u/c"),
    ]
    assert rag.repo_ids(matches) == ["b", "a", "c"]
