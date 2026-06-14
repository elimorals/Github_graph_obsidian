"""Ingestion orchestrator: GitHub → LLM profile → embeddings → relations.

Resilience guarantees:
- Progress is written to Redis every step so the /sync UI shows real %.
- Each repo is processed in isolation; one failure does not poison the batch.
- Transient failures (network, 429/5xx) are retried with exponential backoff.
- The orchestrator never raises out of run_sync — it logs to SyncLog instead.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

import httpx
import redis.asyncio as redis
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI
from pinecone import Pinecone
from sqlalchemy import select, update
from urllib.parse import urlparse

from app.config import get_settings
from app.core.cache import RedisCache
from app.core.embeddings import EmbeddingsClient
from app.core.llm import LLMClient
from app.core.obsidian import ObsidianClient
from app.core.rate_limiter import with_retry
from app.core.vector_store import VectorStoreClient
from app.models.database import create_session_factory
from app.models.schemas import Repo, RepoProfile, RepoRelation, SyncLog
from app.services.obsidian_service import (
    OBSIDIAN_NAMESPACE,
    ObsidianService,
)
from app.worker.content_extractor import ContentExtractor
from app.worker.embedding_generator import EmbeddingGenerator
from app.worker.github_fetcher import GitHubFetcher
from app.worker.relation_builder import RelationBuilder


_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def _should_verify_tls(url: str) -> bool:
    try:
        host = urlparse(url).hostname or ""
    except Exception:
        return True
    return host.lower() not in _LOOPBACK_HOSTS

logger = logging.getLogger(__name__)


class IngestionOrchestrator:
    def __init__(self):
        self.settings = get_settings()
        self.session_factory = create_session_factory()

        # External SDK clients
        self.http_client = httpx.AsyncClient(timeout=30.0)
        self.anthropic = AsyncAnthropic(api_key=self.settings.anthropic_api_key)
        self.openai = AsyncOpenAI(api_key=self.settings.openai_api_key)
        self.pc = Pinecone(api_key=self.settings.pinecone_api_key)
        self.pc_index = self.pc.Index(self.settings.pinecone_index_name)
        self.redis_client = redis.from_url(
            self.settings.redis_url, decode_responses=True
        )
        self.cache = RedisCache(self.redis_client)

        # Domain components
        self.llm = LLMClient(
            self.anthropic,
            self.settings.llm_model_fast,
            self.settings.llm_model_default,
            self.settings.llm_model_heavy,
        )
        self.embeddings = EmbeddingsClient(
            self.openai,
            self.settings.embedding_model,
            self.settings.embedding_dimensions,
        )
        self.vector_store = VectorStoreClient(self.pc_index)
        self.fetcher = GitHubFetcher(
            self.http_client,
            self.settings.github_token,
            self.settings.github_username,
            self.settings.github_stars_per_page,
        )
        self.extractor = ContentExtractor(self.llm, self.fetcher)
        self.generator = EmbeddingGenerator(self.embeddings, self.vector_store)
        self.relation_builder = RelationBuilder(
            self.llm, self.vector_store, self.embeddings
        )

        # Optional Obsidian client for pull_annotations during ingestion
        self.obsidian_http = httpx.AsyncClient(
            timeout=10.0,
            verify=_should_verify_tls(self.settings.obsidian_api_url),
        )
        self.obsidian = ObsidianClient(
            vault_path=self.settings.obsidian_vault_path,
            api_url=self.settings.obsidian_api_url,
            api_token=self.settings.obsidian_api_token,
            http_client=self.obsidian_http,
            root_folder=self.settings.obsidian_root_folder,
        )

    async def _report(self, **kwargs) -> None:
        """Push a snapshot of progress to Redis so the /sync page can poll it."""
        try:
            current = await self.cache.get_sync_status() or {}
            current.update(kwargs)
            await self.cache.set_sync_status(current, ttl=3600)
        except Exception:
            # Never let progress reporting break the pipeline.
            logger.exception("Failed to write sync progress to Redis")

    async def _check_cancel(self) -> bool:
        try:
            return await self.cache.sync_cancel_requested()
        except Exception:
            return False

    async def run_sync(
        self,
        incremental: bool = True,
        reconcile_removed: bool = False,
    ) -> None:
        # Clear any stale cancel flag from a previous aborted run.
        try:
            await self.cache.clear_sync_cancel()
        except Exception:
            pass

        await self._report(
            status="starting",
            processed=0,
            total=0,
            repos_added=0,
            repos_updated=0,
            incremental=incremental,
        )

        async with self.session_factory() as session:
            log = SyncLog(status="running")
            session.add(log)
            await session.commit()

            try:
                # ---------- Phase 1: fetch new stars ----------
                await self._report(status="fetching")

                since_starred_at: str | None = None
                if incremental:
                    stmt = select(Repo).order_by(Repo.starred_at.desc()).limit(1)
                    last_repo = (await session.execute(stmt)).scalar_one_or_none()
                    if last_repo and last_repo.starred_at:
                        since_starred_at = last_repo.starred_at.isoformat()

                async for github_repo in self.fetcher.fetch_starred_repos(
                    since_starred_at
                ):
                    default_branch = github_repo.pop("default_branch", "main")

                    stmt = select(Repo).where(
                        Repo.github_id == github_repo["github_id"]
                    )
                    existing = (
                        await session.execute(stmt)
                    ).scalar_one_or_none()

                    if existing:
                        for k, v in github_repo.items():
                            setattr(existing, k, v)
                        meta = dict(existing.metadata_extra or {})
                        meta["default_branch"] = default_branch
                        existing.metadata_extra = meta
                        existing.sync_status = "pending"
                        log.repos_updated += 1
                    else:
                        new_repo = Repo(
                            metadata_extra={"default_branch": default_branch},
                            **github_repo,
                        )
                        session.add(new_repo)
                        log.repos_added += 1

                await session.commit()
                await self._report(
                    repos_added=log.repos_added,
                    repos_updated=log.repos_updated,
                )

                # ---------- Optional: reconcile unstarred repos (gap 9) ----------
                if reconcile_removed and not incremental:
                    removed_count = await self._reconcile_removed(session, log)
                    await self._report(repos_removed=removed_count)

                # ---------- Phase 2: enrich pending repos ----------
                stmt = select(Repo).where(Repo.sync_status == "pending")
                pending_repos = (await session.execute(stmt)).scalars().all()
                total = len(pending_repos)

                await self._report(
                    status="processing", processed=0, total=total
                )

                processed_ok: list[Repo] = []
                for i, repo in enumerate(pending_repos):
                    if await self._check_cancel():
                        logger.warning("Sync cancelled by user request at repo %s", i)
                        log.status = "cancelled"
                        log.error_message = "Cancelled by user"
                        log.finished_at = datetime.now(timezone.utc)
                        await session.commit()
                        await self._report(
                            status="cancelled", processed=i, total=total
                        )
                        return

                    await self._report(
                        processed=i,
                        total=total,
                        current_repo=repo.full_name,
                    )

                    try:
                        await with_retry(
                            lambda r=repo: self._process_repo(session, r),
                            max_retries=2,
                            base_delay=2.0,
                            max_delay=20.0,
                            retry_on=(
                                httpx.HTTPError,
                                httpx.TimeoutException,
                                asyncio.TimeoutError,
                                ConnectionError,
                            ),
                            on_retry=lambda attempt, e: logger.warning(
                                "Retry %s for %s: %s", attempt + 1, repo.full_name, e
                            ),
                        )
                        processed_ok.append(repo)
                    except Exception as e:
                        logger.exception(
                            "Failed to process %s after retries: %s",
                            repo.full_name,
                            e,
                        )
                        repo.sync_status = "error"
                        await session.commit()

                await self._report(processed=total, total=total)

                # ---------- Phase 3: build relations ----------
                await self._report(status="relating")

                for i, repo in enumerate(processed_ok):
                    if await self._check_cancel():
                        logger.warning(
                            "Sync cancelled by user request during relation phase at %s", i
                        )
                        log.status = "cancelled"
                        log.finished_at = datetime.now(timezone.utc)
                        await session.commit()
                        await self._report(status="cancelled")
                        return

                    await self._report(
                        relating_index=i,
                        relating_total=len(processed_ok),
                        current_repo=repo.full_name,
                    )
                    try:
                        await with_retry(
                            lambda r=repo: self._build_relations_for(session, r),
                            max_retries=2,
                            base_delay=2.0,
                            retry_on=(
                                httpx.HTTPError,
                                httpx.TimeoutException,
                                asyncio.TimeoutError,
                                ConnectionError,
                            ),
                            on_retry=lambda attempt, e: logger.warning(
                                "Relation retry %s for %s: %s",
                                attempt + 1,
                                repo.full_name,
                                e,
                            ),
                        )
                    except Exception as e:
                        logger.exception(
                            "Failed to build relations for %s: %s",
                            repo.full_name,
                            e,
                        )

                log.status = "completed"
                log.finished_at = datetime.now(timezone.utc)
                await session.commit()
                await self._report(
                    status="completed",
                    processed=total,
                    total=total,
                    finished_at=log.finished_at.isoformat(),
                )

            except Exception as e:
                logger.exception("Ingestion failed: %s", e)
                log.status = "failed"
                log.error_message = str(e)[:2000]
                log.finished_at = datetime.now(timezone.utc)
                await session.commit()
                await self._report(status="failed", error_message=str(e)[:500])
                raise

            finally:
                await self._close()

    async def _process_repo(self, session, repo: Repo) -> None:
        """Extract profile + embed for a single repo. Commits at the end."""
        default_branch = (repo.metadata_extra or {}).get("default_branch", "main")
        profile_data = await self.extractor.extract(
            {
                "full_name": repo.full_name,
                "language": repo.language,
                "topics": repo.topics,
                "default_branch": default_branch,
            }
        )
        profile_data["model_used"] = self.settings.llm_model_fast

        # Persist profile (insert or update)
        stmt = select(RepoProfile).where(RepoProfile.repo_id == repo.id)
        existing_profile = (await session.execute(stmt)).scalar_one_or_none()

        if existing_profile:
            for k, v in profile_data.items():
                setattr(existing_profile, k, v)
        else:
            session.add(RepoProfile(repo_id=repo.id, **profile_data))

        # Embeddings
        metadata = {
            "repo_id": str(repo.id),
            "full_name": repo.full_name,
            "language": repo.language or "",
            "categories": profile_data.get("categories", []),
            "technologies": profile_data.get("technologies", []),
            "stars_count": repo.stars_count or 0,
            "complexity_level": profile_data.get("complexity_level", "unknown"),
        }
        await self.generator.generate_for_repo(str(repo.id), profile_data, metadata)

        repo.sync_status = "done"
        repo.last_synced_at = datetime.now(timezone.utc)
        await session.commit()

        # Best-effort: pull user annotations from Obsidian and embed them so
        # the chat can cite them (gap 10). Never block the pipeline on failure.
        if self.obsidian.enabled:
            try:
                await self._index_obsidian_annotations(repo)
            except Exception as e:
                logger.debug(
                    "Could not pull/index Obsidian annotations for %s: %s",
                    repo.full_name,
                    e,
                )

    async def _index_obsidian_annotations(self, repo: Repo) -> None:
        service = ObsidianService(
            db=None,  # not used by pull_annotations
            client=self.obsidian,
            embeddings=self.embeddings,
            vector_store=self.vector_store,
        )
        notes = await service.pull_annotations(repo.full_name)
        if not notes:
            return
        text = notes[:8000]
        vector = (await self.embeddings.generate([text]))[0]
        await asyncio.to_thread(
            self.vector_store.upsert,
            vectors=[
                {
                    "id": f"obsidian:annotation:{repo.id}",
                    "values": vector,
                    "metadata": {
                        "source": "obsidian",
                        "kind": "annotation",
                        "repo_id": str(repo.id),
                        "full_name": repo.full_name,
                    },
                }
            ],
            namespace=OBSIDIAN_NAMESPACE,
        )
        logger.info("Indexed Obsidian annotation for %s (%d chars)", repo.full_name, len(text))

    async def _reconcile_removed(self, session, log: SyncLog) -> int:
        """Mark repos that are no longer starred as removed=True.

        Compares the current GitHub stars page-by-page against the DB. Only
        called on full re-sync with reconcile_removed=True.
        """
        try:
            current_ids: set[int] = set()
            async for item in self.fetcher.fetch_starred_repos():
                current_ids.add(item["github_id"])

            if not current_ids:
                logger.warning("Reconcile aborted: GitHub returned no stars")
                return 0

            stmt = select(Repo.github_id).where(Repo.removed.is_(False))
            db_ids = set((await session.execute(stmt)).scalars().all())
            unstarred = db_ids - current_ids
            if not unstarred:
                return 0

            await session.execute(
                update(Repo)
                .where(Repo.github_id.in_(unstarred))
                .values(removed=True)
            )
            log.repos_removed = len(unstarred)
            await session.commit()
            logger.info("Reconcile: marked %d repos as removed", len(unstarred))
            return len(unstarred)
        except Exception as e:
            logger.exception("Reconcile failed: %s", e)
            return 0

    async def _build_relations_for(self, session, repo: Repo) -> None:
        """Discover and persist relations for a single repo."""
        stmt = select(RepoProfile).where(RepoProfile.repo_id == repo.id)
        profile = (await session.execute(stmt)).scalar_one_or_none()
        if profile is None:
            return

        profile_dict = {
            "repo_id": str(repo.id),
            "full_name": repo.full_name,
            "summary": profile.summary,
            "categories": profile.categories,
            "technologies": profile.technologies,
            "capabilities": profile.capabilities,
            "integration_points": profile.integration_points,
            "use_cases": profile.use_cases,
        }

        relations = await self.relation_builder.find_relations(profile_dict)
        for rel in relations:
            session.add(
                RepoRelation(
                    repo_a_id=rel["repo_a_id"],
                    repo_b_id=rel["repo_b_id"],
                    relation_type=rel["relation_type"],
                    strength=rel["strength"],
                    reasoning=rel["reasoning"],
                )
            )
        await session.commit()

    async def _close(self) -> None:
        for client in (self.http_client, self.obsidian_http):
            try:
                await client.aclose()
            except Exception:
                pass
        try:
            await self.cache.close()
        except Exception:
            pass
