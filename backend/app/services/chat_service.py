"""Conversational RAG over the starred-repo knowledge base.

Persistence strategy:
- DB (`conversations`, `conversation_messages`) is the source of truth.
- Redis is a hot cache for the **active** thread so streaming a turn doesn't
  re-read the whole history from Postgres.
- Cache TTL is 24h; a flush only forces a cold read of DB on the next turn.
"""

import json
import logging
import uuid
from typing import AsyncIterator, Optional

from sqlalchemy import select, func, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import RedisCache
from app.core.llm import LLMClient
from app.core.rag import RAGPipeline
from app.models.schemas import (
    Conversation,
    ConversationMessage,
    ProjectIdea,
    Repo,
    RepoProfile,
)

logger = logging.getLogger(__name__)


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
    def __init__(
        self,
        db: AsyncSession,
        rag: RAGPipeline,
        llm: LLMClient,
        cache: RedisCache,
    ):
        self.db = db
        self.rag = rag
        self.llm = llm
        self.cache = cache

    # ============== Streaming chat ==============

    async def chat(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        filters: Optional[dict] = None,
        use_rerank: bool = True,
    ) -> AsyncIterator[tuple[str, str]]:
        """Yield (text_chunk, conversation_id) tuples while streaming."""
        conv_uuid = await self._resolve_or_create_conversation(conversation_id)
        conv_id_str = str(conv_uuid)

        # 1. RAG context — wider fetch then optional rerank
        matches = await self.rag.search(
            message, top_k=30, namespace="identity", filters=filters
        )
        if use_rerank:
            matches = await self.rag.rerank(message, matches, llm=self.llm, top_k=10)
        else:
            matches = matches[:10]
        context = self.rag.format_context(matches, max_repos=10)

        # 2. Load history (cache → DB)
        history = await self._load_history(conv_uuid)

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
        async for chunk in self.llm.stream(
            messages=messages, system=system, max_tokens=2048
        ):
            chunks.append(chunk)
            yield chunk, conv_id_str

        # 5. Persist (DB + cache)
        full_response = "".join(chunks)
        await self._persist_turn(conv_uuid, message, full_response)

    async def _resolve_or_create_conversation(
        self, conversation_id: Optional[str]
    ) -> uuid.UUID:
        if conversation_id:
            try:
                cid = uuid.UUID(conversation_id)
            except ValueError:
                cid = uuid.uuid4()
            existing = await self.db.get(Conversation, cid)
            if existing:
                return cid
            # Honor the client-supplied id — they may have stored it offline.
            self.db.add(Conversation(id=cid))
            await self.db.commit()
            return cid

        conv = Conversation()
        self.db.add(conv)
        await self.db.commit()
        await self.db.refresh(conv)
        return conv.id

    async def _load_history(self, conv_uuid: uuid.UUID) -> list[dict]:
        cached = await self.cache.get_conversation(str(conv_uuid))
        if cached:
            return cached
        stmt = (
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conv_uuid)
            .order_by(ConversationMessage.created_at.asc())
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        history = [{"role": m.role, "content": m.content} for m in rows]
        # Warm the cache so subsequent turns skip the DB
        for m in history:
            await self.cache.append_to_conversation(str(conv_uuid), m)
        return history

    async def _persist_turn(
        self, conv_uuid: uuid.UUID, user_text: str, assistant_text: str
    ) -> None:
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        self.db.add(
            ConversationMessage(
                conversation_id=conv_uuid, role="user", content=user_text
            )
        )
        self.db.add(
            ConversationMessage(
                conversation_id=conv_uuid,
                role="assistant",
                content=assistant_text,
            )
        )
        conv = await self.db.get(Conversation, conv_uuid)
        if conv is not None:
            conv.last_message_at = now
            conv.message_count = (conv.message_count or 0) + 2
            if not conv.title:
                # Derive a title from the first user message
                conv.title = user_text[:100]
        await self.db.commit()

        await self.cache.append_to_conversation(
            str(conv_uuid), {"role": "user", "content": user_text}
        )
        await self.cache.append_to_conversation(
            str(conv_uuid), {"role": "assistant", "content": assistant_text}
        )

    # ============== Listing / retrieval ==============

    async def list_conversations(
        self,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        """List conversations from DB (paginated, searchable)."""
        # Subquery for first user message of each conversation
        first_msg_subq = (
            select(
                ConversationMessage.conversation_id,
                func.min(ConversationMessage.created_at).label("first_at"),
            )
            .where(ConversationMessage.role == "user")
            .group_by(ConversationMessage.conversation_id)
            .subquery()
        )

        base = select(Conversation).order_by(desc(Conversation.last_message_at))

        if search:
            pat = f"%{search.lower()}%"
            ids_with_match_subq = (
                select(ConversationMessage.conversation_id)
                .where(func.lower(ConversationMessage.content).like(pat))
                .distinct()
                .subquery()
            )
            base = base.where(
                or_(
                    Conversation.id.in_(select(ids_with_match_subq.c.conversation_id)),
                    func.lower(Conversation.title).like(pat)
                    if True
                    else None,
                )
            )

        # Total before pagination
        count_stmt = select(func.count()).select_from(base.subquery())
        total = (await self.db.execute(count_stmt)).scalar() or 0

        rows = (
            (await self.db.execute(base.limit(limit).offset(offset)))
            .scalars()
            .all()
        )

        # Fetch preview last message per conversation in one query
        items: list[dict] = []
        for conv in rows:
            first_msg_stmt = (
                select(ConversationMessage)
                .where(ConversationMessage.conversation_id == conv.id)
                .order_by(ConversationMessage.created_at.asc())
                .limit(1)
            )
            last_msg_stmt = (
                select(ConversationMessage)
                .where(ConversationMessage.conversation_id == conv.id)
                .order_by(ConversationMessage.created_at.desc())
                .limit(1)
            )
            first_msg = (await self.db.execute(first_msg_stmt)).scalar_one_or_none()
            last_msg = (await self.db.execute(last_msg_stmt)).scalar_one_or_none()

            items.append(
                {
                    "id": str(conv.id),
                    "title": conv.title,
                    "first_message": (first_msg.content if first_msg else "")[:120],
                    "last_role": last_msg.role if last_msg else None,
                    "last_message_preview": (
                        last_msg.content if last_msg else ""
                    )[:120],
                    "message_count": conv.message_count,
                    "started_at": conv.started_at.isoformat()
                    if conv.started_at
                    else None,
                    "last_message_at": conv.last_message_at.isoformat()
                    if conv.last_message_at
                    else None,
                }
            )

        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(items) < total,
        }

    async def get_conversation(self, conversation_id: str) -> dict:
        try:
            cid = uuid.UUID(conversation_id)
        except ValueError:
            return {"id": conversation_id, "messages": []}

        stmt = (
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == cid)
            .order_by(ConversationMessage.created_at.asc())
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        return {
            "id": conversation_id,
            "messages": [{"role": m.role, "content": m.content} for m in rows],
        }

    async def delete_conversation(self, conversation_id: str) -> None:
        try:
            cid = uuid.UUID(conversation_id)
        except ValueError:
            return
        conv = await self.db.get(Conversation, cid)
        if conv:
            await self.db.delete(conv)
            await self.db.commit()
        await self.cache.delete_conversation(conversation_id)

    # ============== Other endpoints ==============

    async def query(
        self,
        query: str,
        top_k: int = 20,
        namespace: Optional[str] = None,
        filters: Optional[dict] = None,
    ) -> list[dict]:
        """Vector search + hydrate from DB."""
        matches = await self.rag.search(
            query, top_k=top_k, namespace=namespace, filters=filters
        )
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
            results.append(
                {
                    "id": str(repo.id),
                    "full_name": repo.full_name,
                    "description": repo.description,
                    "language": repo.language,
                    "stars": repo.stars_count or 0,
                    "summary": profile.summary if profile else None,
                    "categories": profile.categories if profile else [],
                    "technologies": profile.technologies if profile else [],
                    "score": score_by_id.get(rid, 0.0),
                }
            )
        return results

    async def suggest(
        self,
        repo_ids: list[uuid.UUID],
        goal: Optional[str] = None,
    ) -> list[dict]:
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
                "summary": (
                    profile.summary if profile else (repo.description or "")
                ),
                "categories": profile.categories if profile else [],
                "technologies": profile.technologies if profile else [],
                "capabilities": profile.capabilities if profile else [],
            }
            for repo, profile in rows
        ]

        user_prompt = json.dumps(
            {"repos": repos_brief, "goal": goal}, indent=2, default=str
        )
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

        for idea in ideas:
            if not isinstance(idea, dict):
                continue
            self.db.add(
                ProjectIdea(
                    title=(idea.get("title") or "Untitled")[:500],
                    description=idea.get("description") or "",
                    repo_ids=list(repo_ids),
                    category=idea.get("category"),
                    feasibility_score=idea.get("feasibility_score"),
                    innovation_score=idea.get("innovation_score"),
                    detailed_plan=idea.get("detailed_plan"),
                )
            )
        await self.db.commit()
        return ideas
