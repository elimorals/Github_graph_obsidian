import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.core.rate_limit_api import api_limiter
from app.dependencies import AppState, set_app_state
from app.api import chat, graph, reports, sync, repos, obsidian
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

logger = logging.getLogger(__name__)


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s · %(levelname)-7s · %(name)s · %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    # Quiet noisy libs
    for noisy in ("httpx", "httpcore", "anthropic", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def configure_sentry(settings: Settings) -> None:
    """Initialize Sentry only if a DSN is configured. Safe no-op otherwise."""
    if not settings.sentry_dsn:
        return
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            integrations=[
                FastApiIntegration(),
                LoggingIntegration(level=logging.INFO, event_level=logging.ERROR),
            ],
            traces_sample_rate=0.1,
            send_default_pii=False,
            release="stargraph@0.1.0",
        )
        logger.info("Sentry initialized")
    except ImportError:
        logger.warning(
            "SENTRY_DSN is set but sentry-sdk is not installed; "
            "skip with `pip install sentry-sdk[fastapi]`"
        )
    except Exception as e:
        logger.warning("Sentry initialization failed: %s", e)


async def validate_pinecone_dims(state: AppState) -> None:
    """Compare the live Pinecone index dimension against settings.

    Doesn't crash the app on mismatch (the user might be running with stub
    keys), but logs an ERROR so it's impossible to miss in dev logs.
    """
    expected = state.settings.embedding_dimensions
    try:
        stats = await asyncio.to_thread(state.vector_store.describe_index_stats)
    except Exception as e:
        logger.warning("Could not query Pinecone for dim validation: %s", e)
        return
    actual = stats.get("dimension")
    if actual is None:
        logger.info("Pinecone reachable; dimension reporting unavailable")
        return
    if actual != expected:
        logger.error(
            "Pinecone dimension mismatch: index=%s settings.embedding_dimensions=%s — "
            "embeddings will fail at upsert/query. Recreate the index with the "
            "correct dimension or update EMBEDDING_DIMENSIONS to match.",
            actual,
            expected,
        )
    else:
        logger.info(
            "Pinecone OK · dim=%s · vectors=%s · namespaces=%s",
            actual,
            stats.get("total_vector_count"),
            stats.get("namespaces") or [],
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    configure_sentry(settings)
    state = AppState(settings)
    set_app_state(state)
    # Boot-time integrity checks (best-effort, non-blocking)
    await validate_pinecone_dims(state)
    yield
    await state.close()
    set_app_state(None)


# Build app and CORS at module load so the settings are read once.
_settings = get_settings()

app = FastAPI(
    title="StarGraph API",
    description="API for exploring GitHub stars with RAG and Graphs",
    version="0.1.0",
    lifespan=lifespan,
)

app.state.limiter = api_limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.cors_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(sync.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(graph.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(repos.router, prefix="/api")
app.include_router(obsidian.router, prefix="/api")


@app.get("/")
async def root():
    return {"message": "Welcome to StarGraph API", "docs": "/docs"}
