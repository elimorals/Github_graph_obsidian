import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.dependencies import AppState, set_app_state
from app.api import chat, graph, reports, sync, repos, obsidian


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s · %(levelname)-7s · %(name)s · %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    # Quiet noisy libs
    for noisy in ("httpx", "httpcore", "anthropic", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    state = AppState(settings)
    set_app_state(state)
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
