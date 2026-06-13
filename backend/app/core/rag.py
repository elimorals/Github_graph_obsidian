from __future__ import annotations

import json
import logging

from app.core.embeddings import EmbeddingsClient
from app.core.vector_store import VectorStoreClient

logger = logging.getLogger(__name__)


RERANK_PROMPT = """You are a relevance ranker. Given a user query and {n} candidate repositories, score each repo's relevance to the query from 0.0 (irrelevant) to 1.0 (perfect match).

Query: {query}

Candidates:
{candidates}

Respond with ONLY a JSON array of {n} floats, in the same order as the candidates above. Example: [0.92, 0.15, 0.74]. No prose, no fences."""


class RAGPipeline:
    """Embed a query, search Pinecone, and format hits as LLM context.

    Vector store has 3 namespaces:
    - identity: summary + categories + technologies (best for "what is X")
    - content: raw README + key files (best for code-level questions)
    - integration: capabilities + integration points + use cases (best for "what works with X")
    """

    DEFAULT_NAMESPACE = "identity"

    def __init__(self, embeddings: EmbeddingsClient, vector_store: VectorStoreClient):
        self.embeddings = embeddings
        self.vector_store = vector_store

    async def search(
        self,
        query: str,
        top_k: int = 20,
        namespace: str | None = None,
        filters: dict | None = None,
    ) -> list[dict]:
        ns = namespace or self.DEFAULT_NAMESPACE
        vectors = await self.embeddings.generate([query])
        return self.vector_store.query(
            vector=vectors[0],
            namespace=ns,
            top_k=top_k,
            filter=filters,
        )

    def format_context(self, matches: list[dict], max_repos: int = 10) -> str:
        """Dedupe matches by repo_id and render as markdown for LLM consumption."""
        unique: dict[str, dict] = {}
        for m in matches:
            repo_id = (m.get("metadata") or {}).get("repo_id")
            if repo_id and repo_id not in unique:
                unique[repo_id] = m
            if len(unique) >= max_repos:
                break

        if not unique:
            return "No relevant repositories found."

        lines: list[str] = []
        for i, m in enumerate(unique.values(), 1):
            md = m.get("metadata") or {}
            name = md.get("full_name", "unknown")
            language = md.get("language") or "unknown"
            categories = md.get("categories") or []
            technologies = md.get("technologies") or []
            score = m.get("score", 0.0)
            lines.append(
                f"{i}. **{name}** (relevance={score:.3f})\n"
                f"   - Language: {language}\n"
                f"   - Categories: {', '.join(categories) if categories else 'n/a'}\n"
                f"   - Technologies: {', '.join(technologies) if technologies else 'n/a'}"
            )
        return "\n".join(lines)

    async def rerank(
        self,
        query: str,
        matches: list[dict],
        llm,  # LLMClient — type kept loose to avoid circular import
        top_k: int = 10,
        model: str | None = None,
    ) -> list[dict]:
        """Re-rank vector candidates with an LLM scoring pass.

        Useful because vector similarity alone misses intent. The LLM sees the
        query plus a compact line per candidate and returns one float each.
        Returns at most top_k matches, sorted by combined (rerank * vector) score.
        """
        if not matches:
            return matches

        # Dedupe by repo_id while preserving rank order — we only rerank distinct repos.
        seen: dict[str, dict] = {}
        for m in matches:
            rid = (m.get("metadata") or {}).get("repo_id")
            if rid and rid not in seen:
                seen[rid] = m
        unique = list(seen.values())
        if not unique:
            return matches[:top_k]

        # Build candidate lines
        lines: list[str] = []
        for i, m in enumerate(unique, 1):
            md = m.get("metadata") or {}
            name = md.get("full_name", "unknown")
            cats = ", ".join(md.get("categories") or [])
            techs = ", ".join((md.get("technologies") or [])[:5])
            lines.append(f"{i}. {name} — Categories: {cats or 'n/a'} — Tech: {techs or 'n/a'}")

        prompt = RERANK_PROMPT.format(
            n=len(unique),
            query=query,
            candidates="\n".join(lines),
        )

        try:
            text = await llm.complete(
                messages=[{"role": "user", "content": prompt}],
                model=model or llm.model_fast,
                max_tokens=256,
            )
            scores = self._parse_score_array(text, expected=len(unique))
        except Exception as e:
            logger.warning("Rerank failed, falling back to vector scores: %s", e)
            return matches[:top_k]

        # Combine: 0.7 * rerank + 0.3 * normalized vector score
        scored: list[tuple[float, dict]] = []
        for cand, s in zip(unique, scores):
            vector_score = float(cand.get("score") or 0.0)
            combined = 0.7 * s + 0.3 * vector_score
            cand_copy = dict(cand)
            cand_copy["rerank_score"] = s
            cand_copy["combined_score"] = combined
            scored.append((combined, cand_copy))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored[:top_k]]

    @staticmethod
    def _parse_score_array(text: str, expected: int) -> list[float]:
        text = text.strip()
        # Strip fences if any
        if text.startswith("```"):
            end = text.find("```", 3)
            if end != -1:
                text = text[3:end]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()
        # Extract first array
        start = text.find("[")
        end = text.rfind("]")
        if start == -1 or end <= start:
            raise ValueError("no JSON array in rerank response")
        arr = json.loads(text[start : end + 1])
        if not isinstance(arr, list):
            raise ValueError("rerank response is not a list")
        if len(arr) != expected:
            # Pad/truncate to expected length so we don't crash; missing → 0.
            arr = list(arr)[:expected] + [0.0] * max(0, expected - len(arr))
        return [max(0.0, min(1.0, float(x))) for x in arr]

    def repo_ids(self, matches: list[dict]) -> list[str]:
        """Extract unique repo_ids preserving rank order."""
        seen: set[str] = set()
        ordered: list[str] = []
        for m in matches:
            rid = (m.get("metadata") or {}).get("repo_id")
            if rid and rid not in seen:
                seen.add(rid)
                ordered.append(rid)
        return ordered
