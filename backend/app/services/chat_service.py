import json
import uuid
from typing import AsyncIterator, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schemas import Repo, RepoProfile, ProjectIdea
from app.core.cache import RedisCache
from app.core.llm import LLMClient
from app.core.rag import RAGPipeline


CHAT_SYSTEM_PROMPT = """You are StarGraph, an assistant that helps the user explore their GitHub starred repositories.

You have access to a curated knowledge base of the user's starred repos, including their summaries, categories, technologies, and capabilities.

When answering:
- Cite specific repositories by name (e.g., "owner/repo")
- Be concise — prefer bullet points
- If the retrieved context is insufficient, say so rather than inventing details
- Recommend complementary repos when relevant
"""


SUGGEST_SYSTEM_PROMPT = """You are a creative tech-product strategist. Given a list of GitHub repositories (with summaries, categories, technologies), generate 3 to 5 concrete project ideas that combine them in non-obvious ways.

Respond with ONLY a JSON array (no markdown fences). Each object must have:
{
  "title": "short, evocative title",
  "description": "2-3 sentences",
  "category": "AI tool|Web app|CLI|Data pipeline|etc",
  "feasibility_score": 0.0,
  "innovation_score": 0.0,
  "detailed_plan": "3-5 bullet points on how to build it"
}
"""


class ChatService:
    """Conversational RAG over the starred-repo knowledge base."""

    def __init__(self, db: AsyncSession, rag: RAGPipeline, llm: LLMClient, cache: RedisCache):
        self.db = db
        self.rag = rag
        self.llm = llm
        self.cache = cache

    async def chat(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        filters: Optional[dict] = None,
    ) -> AsyncIterator[tuple[str, str]]:
        """Yield (text_chunk, conversation_id) tuples while streaming the LLM response."""
        conv_id = conversation_id or str(uuid.uuid4())

        # 1. Retrieve context — fetch wider, rerank, keep top 10
        matches = await self.rag.search(message, top_k=30, namespace="identity", filters=filters)
        matches = await self.rag.rerank(message, matches, llm=self.llm, top_k=10)
        context = self.rag.format_context(matches, max_repos=10)

        # 2. Load history
        history = await self.cache.get_conversation(conv_id)

        # 3. Build messages
        system = f"{CHAT_SYSTEM_PROMPT}\n\n## Relevant repositories\n{context}"
        messages: list[dict] = [
            {"role": m["role"], "content": m["content"]}
            for m in history
            if m.get("role") in ("user", "assistant")
        ]
        messages.append({"role": "user", "content": message})

        # 4. Stream
        chunks: list[str] = []
        async for chunk in self.llm.stream(messages=messages, system=system, max_tokens=2048):
            chunks.append(chunk)
            yield chunk, conv_id

        # 5. Persist turn after streaming completes
        full_response = "".join(chunks)
        await self.cache.append_to_conversation(conv_id, {"role": "user", "content": message})
        await self.cache.append_to_conversation(conv_id, {"role": "assistant", "content": full_response})

    async def query(
        self,
        query: str,
        top_k: int = 20,
        namespace: Optional[str] = None,
        filters: Optional[dict] = None,
    ) -> list[dict]:
        """Vector search + hydrate from DB. Returns results in similarity-rank order."""
        matches = await self.rag.search(query, top_k=top_k, namespace=namespace, filters=filters)
        repo_ids = self.rag.repo_ids(matches)
        if not repo_ids:
            return []

        repo_uuids = [uuid.UUID(rid) for rid in repo_ids]
        stmt = (
            select(Repo, RepoProfile)
            .outerjoin(RepoProfile, RepoProfile.repo_id == Repo.id)
            .where(Repo.id.in_(repo_uuids))
        )
        rows = (await self.db.execute(stmt)).all()
        by_id = {str(repo.id): (repo, profile) for repo, profile in rows}

        # Map score by repo_id from matches (first occurrence)
        score_by_id: dict[str, float] = {}
        for m in matches:
            rid = (m.get("metadata") or {}).get("repo_id")
            if rid and rid not in score_by_id:
                score_by_id[rid] = m.get("score", 0.0)

        results: list[dict] = []
        for rid in repo_ids:
            if rid not in by_id:
                continue
            repo, profile = by_id[rid]
            results.append({
                "id": str(repo.id),
                "full_name": repo.full_name,
                "description": repo.description,
                "language": repo.language,
                "stars": repo.stars_count or 0,
                "summary": profile.summary if profile else None,
                "categories": profile.categories if profile else [],
                "technologies": profile.technologies if profile else [],
                "score": score_by_id.get(rid, 0.0),
            })
        return results

    async def list_conversations(self) -> list[dict]:
        """Enumerate chat threads stored in Redis with a short preview."""
        ids = await self.cache.list_conversation_ids()
        out: list[dict] = []
        for cid in ids:
            history = await self.cache.get_conversation(cid)
            if not history:
                continue
            first = next((m for m in history if m.get("role") == "user"), {}) or history[0]
            last = history[-1] if history else {}
            out.append({
                "id": cid,
                "first_message": (first.get("content") or "")[:120],
                "last_role": last.get("role"),
                "last_message_preview": (last.get("content") or "")[:120],
                "message_count": len(history),
            })
        # Most recent first by sheer count → keep simple ordering
        out.sort(key=lambda x: x["message_count"], reverse=True)
        return out

    async def get_conversation(self, conversation_id: str) -> dict:
        history = await self.cache.get_conversation(conversation_id)
        return {"id": conversation_id, "messages": history}

    async def delete_conversation(self, conversation_id: str) -> None:
        await self.cache.delete_conversation(conversation_id)

    async def suggest(
        self,
        repo_ids: list[uuid.UUID],
        goal: Optional[str] = None,
    ) -> list[dict]:
        """Generate (and persist) 3-5 project ideas combining the given repos."""
        if not repo_ids:
            return []

        stmt = (
            select(Repo, RepoProfile)
            .outerjoin(RepoProfile, RepoProfile.repo_id == Repo.id)
            .where(Repo.id.in_(repo_ids))
        )
        rows = (await self.db.execute(stmt)).all()
        repos_brief = [
            {
                "name": repo.full_name,
                "summary": (profile.summary if profile else (repo.description or "")),
                "categories": profile.categories if profile else [],
                "technologies": profile.technologies if profile else [],
                "capabilities": profile.capabilities if profile else [],
            }
            for repo, profile in rows
        ]

        user_prompt = json.dumps({"repos": repos_brief, "goal": goal}, indent=2, default=str)
        response_text = await self.llm.complete(
            messages=[{"role": "user", "content": user_prompt}],
            system=SUGGEST_SYSTEM_PROMPT,
            max_tokens=2048,
        )

        try:
            ideas = json.loads(response_text)
            if not isinstance(ideas, list):
                ideas = []
        except json.JSONDecodeError:
            ideas = []

        # Persist
        for idea in ideas:
            if not isinstance(idea, dict):
                continue
            self.db.add(ProjectIdea(
                title=(idea.get("title") or "Untitled")[:500],
                description=idea.get("description") or "",
                repo_ids=list(repo_ids),
                category=idea.get("category"),
                feasibility_score=idea.get("feasibility_score"),
                innovation_score=idea.get("innovation_score"),
                detailed_plan=idea.get("detailed_plan"),
            ))
        await self.db.commit()

        return ideas
