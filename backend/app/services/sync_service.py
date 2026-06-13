from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING

from sqlalchemy import select, func, desc, distinct, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schemas import Repo, RepoProfile, RepoRelation, SyncLog, ProjectIdea
from app.core.cache import RedisCache

if TYPE_CHECKING:
    from app.dependencies import AppState

logger = logging.getLogger(__name__)

# Cache external probe results for this long to avoid hammering APIs during polling.
EXTERNAL_HEALTH_TTL_SECONDS = 60


class SyncService:
    """Read-only operations around sync state and aggregate stats.

    db can be None for endpoints that only consult cache (e.g. /sync/trigger
    early-return when a sync is already running).

    Response shapes are deliberately flat (with nested fields kept for backwards
    compatibility) because the frontend pages read top-level keys like
    `status`, `repos_added`, `db`, `redis`, `total_repos`, etc.
    """

    def __init__(
        self,
        db: AsyncSession | None,
        cache: RedisCache,
        app_state: "AppState | None" = None,
    ):
        self.db = db
        self.cache = cache
        self.app_state = app_state

    async def get_status(self) -> dict:
        result: dict = {
            "status": "idle",
            "repos_added": 0,
            "repos_updated": 0,
            "repos_removed": 0,
            "started_at": None,
            "finished_at": None,
            "error_message": None,
            "latest": None,
            "current": None,
        }

        if self.db is not None:
            stmt = select(SyncLog).order_by(desc(SyncLog.started_at)).limit(1)
            log = (await self.db.execute(stmt)).scalar_one_or_none()
            if log:
                latest = {
                    "id": str(log.id),
                    "status": log.status,
                    "started_at": log.started_at.isoformat() if log.started_at else None,
                    "finished_at": log.finished_at.isoformat() if log.finished_at else None,
                    "repos_added": log.repos_added,
                    "repos_updated": log.repos_updated,
                    "repos_removed": log.repos_removed,
                    "error_message": log.error_message,
                }
                result["latest"] = latest
                for k, v in latest.items():
                    if k != "id":
                        result[k] = v

        current = await self.cache.get_sync_status()
        if current:
            result["current"] = current
            # An in-flight sync overrides the latest SyncLog summary.
            if isinstance(current, dict):
                if "status" in current:
                    result["status"] = current["status"]
                for k in ("total", "processed", "repos_added", "repos_updated", "repos_removed"):
                    if k in current:
                        result[k] = current[k]

        return result

    async def get_stats(self) -> dict:
        if self.db is None:
            return {}

        async def _count(stmt) -> int:
            return (await self.db.execute(stmt)).scalar() or 0

        repos_total = await _count(select(func.count(Repo.id)))
        profiles_total = await _count(select(func.count(RepoProfile.id)))
        relations_total = await _count(select(func.count(RepoRelation.id)))
        ideas_total = await _count(select(func.count(ProjectIdea.id)))
        pending = await _count(select(func.count(Repo.id)).where(Repo.sync_status == "pending"))
        done = await _count(select(func.count(Repo.id)).where(Repo.sync_status == "done"))
        errored = await _count(select(func.count(Repo.id)).where(Repo.sync_status == "error"))

        # Distinct category count across all profile category arrays.
        cat_subq = select(func.unnest(RepoProfile.categories).label("cat")).subquery()
        categories_count = await _count(select(func.count(distinct(cat_subq.c.cat))))

        lang_rows = (await self.db.execute(
            select(Repo.language, func.count(Repo.id))
            .where(Repo.language.is_not(None))
            .group_by(Repo.language)
            .order_by(func.count(Repo.id).desc())
            .limit(10)
        )).all()
        top_languages = [{"language": lang, "count": cnt} for lang, cnt in lang_rows]

        return {
            # Frontend-facing aliases
            "total_repos": repos_total,
            "categories_count": categories_count,
            "relations_count": relations_total,
            "ideas_count": ideas_total,
            # Original verbose names (kept for tooling/scripts)
            "repos_total": repos_total,
            "profiles_total": profiles_total,
            "relations_total": relations_total,
            "ideas_total": ideas_total,
            "sync_status_counts": {
                "pending": pending,
                "done": done,
                "error": errored,
            },
            "top_languages": top_languages,
        }

    async def health_check(self) -> dict:
        db_status = "ok"
        redis_status = "ok"
        overall = "ok"

        try:
            if self.db is not None:
                await self.db.execute(text("SELECT 1"))
        except Exception:
            db_status = "error"
            overall = "degraded"

        if not await self.cache.ping():
            redis_status = "error"
            overall = "degraded"

        external = await self._external_health()
        for k in ("pinecone", "github", "anthropic", "openai"):
            if external.get(k) == "error":
                overall = "degraded"

        return {
            "status": overall,
            "db": db_status,
            "redis": redis_status,
            "pinecone": external.get("pinecone", "not measured"),
            "github": external.get("github", "not measured"),
            "anthropic": external.get("anthropic", "not measured"),
            "openai": external.get("openai", "not measured"),
            "github_rate_remaining": external.get("github_rate_remaining"),
            "checks": {
                "database": db_status,
                "redis": redis_status,
            },
        }

    async def _external_health(self) -> dict:
        """Probe Pinecone / GitHub / Anthropic / OpenAI. Cached for EXTERNAL_HEALTH_TTL_SECONDS."""
        cached = await self.cache.get_json("health:external")
        if cached and isinstance(cached, dict):
            checked_at = cached.get("_checked_at", 0)
            if time.time() - checked_at < EXTERNAL_HEALTH_TTL_SECONDS:
                return cached

        if self.app_state is None:
            # No clients available — emit "not measured" for all.
            empty = {"_checked_at": time.time()}
            await self.cache.set_json("health:external", empty, ttl=EXTERNAL_HEALTH_TTL_SECONDS * 2)
            return empty

        # Run probes concurrently so health check stays under ~3s.
        results = await asyncio.gather(
            self._probe_pinecone(),
            self._probe_github(),
            self._probe_anthropic(),
            self._probe_openai(),
            return_exceptions=False,
        )
        out: dict = {
            "pinecone": results[0],
            "github": results[1][0],
            "github_rate_remaining": results[1][1],
            "anthropic": results[2],
            "openai": results[3],
            "_checked_at": time.time(),
        }
        await self.cache.set_json(
            "health:external", out, ttl=EXTERNAL_HEALTH_TTL_SECONDS * 2
        )
        return out

    async def _probe_pinecone(self) -> str:
        assert self.app_state is not None
        try:
            # Pinecone client is sync; offload to a thread so we don't block the loop.
            await asyncio.wait_for(
                asyncio.to_thread(self.app_state.pinecone_index.describe_index_stats),
                timeout=5.0,
            )
            return "ok"
        except Exception as e:
            logger.debug("Pinecone probe failed: %s", e)
            return "error"

    async def _probe_github(self) -> tuple[str, int | None]:
        assert self.app_state is not None
        try:
            resp = await self.app_state.http_client.get(
                "https://api.github.com/rate_limit",
                headers={
                    "Authorization": f"Bearer {self.app_state.settings.github_token}",
                    "Accept": "application/vnd.github.v3+json",
                },
                timeout=5.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                remaining = data.get("resources", {}).get("core", {}).get("remaining")
                return "ok", remaining
            return "error", None
        except Exception as e:
            logger.debug("GitHub probe failed: %s", e)
            return "error", None

    async def _probe_anthropic(self) -> str:
        assert self.app_state is not None
        try:
            # models.list() is the cheapest validated call: no token billing.
            await asyncio.wait_for(self.app_state.anthropic.models.list(limit=1), timeout=5.0)
            return "ok"
        except Exception as e:
            logger.debug("Anthropic probe failed: %s", e)
            return "error"

    async def _probe_openai(self) -> str:
        assert self.app_state is not None
        try:
            await asyncio.wait_for(self.app_state.openai.models.list(), timeout=5.0)
            return "ok"
        except Exception as e:
            logger.debug("OpenAI probe failed: %s", e)
            return "error"
