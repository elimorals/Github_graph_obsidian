from typing import AsyncIterator
from urllib.parse import urlparse
import httpx
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI
from pinecone import Pinecone
import redis.asyncio as redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.database import create_engine, create_session_factory
from app.core.llm import LLMClient
from app.core.embeddings import EmbeddingsClient
from app.core.vector_store import VectorStoreClient
from app.core.cache import RedisCache
from app.core.rag import RAGPipeline
from app.core.obsidian import ObsidianClient


_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def _should_verify_tls(url: str) -> bool:
    """Skip TLS verification only for loopback targets (no MITM surface).
    Any non-loopback host keeps verification on — provide a real cert there."""
    try:
        host = urlparse(url).hostname or ""
    except Exception:
        return True
    return host.lower() not in _LOOPBACK_HOSTS


class AppState:
    """Container for application-wide singletons (SDK clients, DB engine, cache).

    Constructed once in main.py's lifespan and shared across all requests.
    """

    def __init__(self, settings: Settings):
        self.settings = settings

        # External SDK clients
        self.anthropic = AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.openai = AsyncOpenAI(api_key=settings.openai_api_key)
        self.pinecone = Pinecone(api_key=settings.pinecone_api_key)
        self.pinecone_index = self.pinecone.Index(settings.pinecone_index_name)
        self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
        self.http_client = httpx.AsyncClient(timeout=10.0)
        # Obsidian's Local REST API uses a self-signed cert by default.
        # Disabling TLS verification is only safe when the target is loopback
        # (no network in between → no MITM surface). For any non-loopback host
        # we keep verification on so the user must provide a real cert.
        self.obsidian_http = httpx.AsyncClient(
            timeout=10.0,
            verify=_should_verify_tls(settings.obsidian_api_url),
        )

        # Domain clients
        self.llm = LLMClient(
            self.anthropic,
            settings.llm_model_fast,
            settings.llm_model_default,
            settings.llm_model_heavy,
        )
        self.embeddings = EmbeddingsClient(
            self.openai,
            settings.embedding_model,
            settings.embedding_dimensions,
        )
        self.vector_store = VectorStoreClient(self.pinecone_index)
        self.cache = RedisCache(self.redis_client)
        self.rag = RAGPipeline(self.embeddings, self.vector_store)
        self.obsidian = ObsidianClient(
            vault_path=settings.obsidian_vault_path,
            api_url=settings.obsidian_api_url,
            api_token=settings.obsidian_api_token,
            http_client=self.obsidian_http,
            root_folder=settings.obsidian_root_folder,
        )

        # Database
        self.engine = create_engine()
        self.session_factory = create_session_factory(self.engine)

    async def close(self) -> None:
        try:
            await self.cache.close()
        except Exception:
            pass
        try:
            await self.http_client.aclose()
        except Exception:
            pass
        try:
            await self.obsidian_http.aclose()
        except Exception:
            pass
        try:
            await self.engine.dispose()
        except Exception:
            pass


_app_state: AppState | None = None


def set_app_state(state: AppState | None) -> None:
    global _app_state
    _app_state = state


def get_app_state() -> AppState:
    if _app_state is None:
        raise RuntimeError("AppState not initialized; FastAPI lifespan did not run.")
    return _app_state


async def get_db_session() -> AsyncIterator[AsyncSession]:
    state = get_app_state()
    async with state.session_factory() as session:
        yield session
