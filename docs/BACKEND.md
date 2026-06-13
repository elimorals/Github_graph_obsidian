# Backend

Guía profunda del backend FastAPI: estructura, lifecycle, services, worker pipeline, RAG, resilience, integraciones.

> **Stack**: Python 3.12 · FastAPI 0.115 · SQLAlchemy 2 async · Alembic · Postgres 16 · Redis 7 · Pinecone 6 · Anthropic SDK · OpenAI SDK · httpx · sse-starlette

---

## 1 · Layout del código

```
backend/
├── alembic/
│   ├── env.py                     # async migrations setup
│   └── versions/
│       └── 001_initial_schema.py  # 6 tablas + índices
├── app/
│   ├── main.py                    # FastAPI app + lifespan + routers
│   ├── config.py                  # pydantic-settings (env vars)
│   ├── dependencies.py            # AppState (singleton de todos los clients)
│   ├── api/                       # 6 routers thin
│   │   ├── chat.py
│   │   ├── graph.py
│   │   ├── repos.py
│   │   ├── reports.py
│   │   ├── sync.py
│   │   └── obsidian.py
│   ├── services/                  # lógica de dominio
│   │   ├── chat_service.py
│   │   ├── graph_service.py
│   │   ├── repos_service.py
│   │   ├── report_service.py
│   │   ├── sync_service.py
│   │   └── obsidian_service.py
│   ├── core/                      # clientes y abstracciones reusables
│   │   ├── llm.py
│   │   ├── embeddings.py
│   │   ├── vector_store.py
│   │   ├── rag.py
│   │   ├── cache.py
│   │   ├── rate_limiter.py
│   │   └── obsidian.py
│   ├── models/
│   │   ├── database.py            # create_engine, session_factory
│   │   └── schemas.py             # 6 modelos SQLAlchemy
│   └── worker/                    # ingestion pipeline (offline)
│       ├── github_fetcher.py
│       ├── content_extractor.py
│       ├── embedding_generator.py
│       ├── relation_builder.py
│       ├── ingestion.py           # orquestador
│       └── cli.py                 # entry point
├── tests/
├── scripts/
│   └── entrypoint.sh              # Docker entrypoint (wait Postgres + alembic + uvicorn)
├── Dockerfile                     # multi-stage Python 3.12 slim
├── pytest.ini                     # asyncio_mode = auto
└── requirements.txt
```

---

## 2 · Lifecycle de la app

### 2.1 Boot (`app/main.py`)

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    state = AppState(settings)        # ← construye TODOS los clients
    set_app_state(state)
    yield
    await state.close()
    set_app_state(None)
```

Una sola instancia de cada cliente (Anthropic, OpenAI, Pinecone, Redis, httpx, SQLAlchemy engine) compartida entre todas las requests. Esto:
- Evita reconstruir clientes en cada handler
- Permite testear inyectando un AppState mock
- Garantiza cleanup en shutdown

### 2.2 CORS

Lee `cors_origins` del Settings (default `http://localhost:3000`, separado por comas). **No** usa `*`.

### 2.3 Routers

Montados todos bajo `/api`:

```python
app.include_router(sync.router, prefix="/api")       # /api/sync/*
app.include_router(chat.router, prefix="/api")       # /api/chat/*
app.include_router(graph.router, prefix="/api")      # /api/graph/*
app.include_router(reports.router, prefix="/api")    # /api/reports/*
app.include_router(repos.router, prefix="/api")      # /api/repos/*
app.include_router(obsidian.router, prefix="/api")   # /api/obsidian/*
```

---

## 3 · AppState (`app/dependencies.py`)

Container de singletons. Su rol es **eliminar el boilerplate de wiring** en cada handler.

```python
class AppState:
    def __init__(self, settings: Settings):
        # SDK clients
        self.anthropic = AsyncAnthropic(...)
        self.openai = AsyncOpenAI(...)
        self.pinecone = Pinecone(...)
        self.pinecone_index = self.pinecone.Index(...)
        self.redis_client = redis.from_url(...)
        self.http_client = httpx.AsyncClient(timeout=10.0)
        self.obsidian_http = httpx.AsyncClient(
            timeout=10.0,
            verify=_should_verify_tls(settings.obsidian_api_url),  # loopback-only OFF
        )

        # Domain clients
        self.llm = LLMClient(self.anthropic, ...)
        self.embeddings = EmbeddingsClient(self.openai, ...)
        self.vector_store = VectorStoreClient(self.pinecone_index)
        self.cache = RedisCache(self.redis_client)
        self.rag = RAGPipeline(self.embeddings, self.vector_store)
        self.obsidian = ObsidianClient(...)

        # Database
        self.engine = create_engine()
        self.session_factory = create_session_factory(self.engine)
```

Cada router lo consume via FastAPI Depends:

```python
@router.post("/some-endpoint")
async def handler(
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = SomeService(db, state.cache, state.llm)
    return await service.do_something()
```

---

## 4 · Services

Patrón **thin router → fat service**:
- Routers solo parsean params y delegan
- Toda lógica de dominio vive en services
- Tests pueden testear services sin levantar FastAPI

### 4.1 `ChatService`

Responsabilidades:
1. **Chat RAG con re-rank** (`chat()`): SSE generator. Embed query → vector search top-30 → rerank Claude → top-10 → format context → stream LLM
2. **Vector query directo** (`query()`): sin LLM, solo search + hydrate desde DB
3. **Sugerir ideas** (`suggest()`): persiste cada idea en `project_ideas`
4. **Gestión de conversaciones**: list, get, delete via Redis

Memory de conversaciones en Redis con TTL 24h, cap a `MAX_CHAT_TURNS=20` pares user/assistant. El cap previene context windows infinitos.

### 4.2 `GraphService`

Tres operaciones:
- `get_graph()`: filtra repos por categoria/lenguaje, ordena por stars desc, devuelve nodos + aristas con strength >= threshold
- `get_clusters()`: agrupa repos por primera categoría del perfil
- `get_neighbors()`: BFS desde un repo con profundidad 1-2 y strength mínimo

Implementación con SQLAlchemy 2 async style:
```python
stmt = select(Repo, RepoProfile).outerjoin(RepoProfile, ...).where(...)
rows = (await self.db.execute(stmt)).all()
```

### 4.3 `ReposService`

Catálogo plano con búsqueda. ILIKE en full_name + description + summary:

```python
base = base.where(or_(
    func.lower(Repo.full_name).like(pat),
    and_(Repo.description.is_not(None), func.lower(Repo.description).like(pat)),
    and_(RepoProfile.summary.is_not(None), func.lower(RepoProfile.summary).like(pat)),
))
```

Sort dinámico via `SORT_COLUMNS` dict. Total count separado para paginación correcta.

### 4.4 `ReportService`

Streaming con Claude Opus (model_heavy). Cuatro tipos:

```python
REPORT_PROMPTS = {
    "full_landscape": "Generate a comprehensive landscape report...",
    "project_ideas": "Generate 10-15 concrete project ideas...",
    "tech_stack_combos": "Identify the most powerful tech-stack combinations...",
    "gap_analysis": "Analyze the starred repos for capability gaps...",
}
```

Export: markdown crudo o HTML standalone con Fraunces + IBM Plex (Google Fonts) y estilos Celestial Cartography embebidos.

### 4.5 `SyncService`

Read-only. **Health checks reales** concurrentes con `asyncio.gather`:

```python
results = await asyncio.gather(
    self._probe_pinecone(),    # describe_index_stats() via to_thread
    self._probe_github(),       # /rate_limit endpoint
    self._probe_anthropic(),    # models.list(limit=1) — cero costo
    self._probe_openai(),       # models.list() — cero costo
)
```

Cached 60s en Redis para evitar spam (la UI polea cada 5s).

Stats agregadas via subqueries:
```python
cat_subq = select(func.unnest(RepoProfile.categories).label("cat")).subquery()
categories_count = await _count(select(func.count(distinct(cat_subq.c.cat))))
```

### 4.6 `ObsidianService`

Cuatro operaciones de alto nivel:
- `export_repo(id)`: una nota con frontmatter + summary + capabilities + wikilinks
- `export_all_repos(limit?)`: bulk, idempotente
- `export_report(id)`: report a `Reports/YYYY-MM-DD slug.md`
- `sync_user_notes()`: lee `Notes/*.md` no auto-generadas, las embebe a Pinecone namespace `obsidian`

Render de notas usa `ObsidianClient.build_frontmatter()` (YAML) + `wikilink()` para `[[owner-other|owner/other]]`.

---

## 5 · Core layer

### 5.1 `LLMClient`

Wrapper sobre Anthropic SDK. Centraliza:
- `classify_repo()` / `classify_relation()` — calls específicos del worker
- `complete()` / `stream()` — generic helpers para chat/reports
- `_parse_llm_json()` — robustez crítica para todo lo anterior

`_parse_llm_json` maneja 3 fobias clásicas de Claude:
1. Envolver JSON en ` ```json fences ` pese a la instrucción
2. Agregar prose ("Here's the JSON: ...")
3. Devolver fragmentos sin keys requeridas

Estrategia:
```python
for attempt in range(max_attempts):
    text = response.content[0].text.strip()
    # strip markdown fences
    if text.startswith("```"): ...
    # extract first JSON object
    if not text.startswith("{"): text = text[text.find("{"):text.rfind("}")+1]
    data = json.loads(text)
    # validate required keys
    if missing: raise ValueError(...)
    return data
    # on failure: refuerza prompt y reintenta
    suffix = "[RETRY] Respond ONLY with JSON..."
```

### 5.2 `EmbeddingsClient`

Trivial wrapper sobre OpenAI:
```python
async def generate(self, texts: list[str]) -> list[list[float]]:
    response = await self.client.embeddings.create(
        model=self.model,           # text-embedding-3-large
        input=texts,
        dimensions=self.dimensions, # 3072
    )
    return [item.embedding for item in response.data]
```

### 5.3 `VectorStoreClient`

Wrapper sobre Pinecone index con namespaces:
```python
def upsert(self, vectors: list[dict], namespace: str)
def query(self, vector: list[float], namespace: str, top_k: int = 20, filter: dict | None = None)
def delete_by_repo(self, repo_id: str)  # borra del repo en los 3 namespaces
```

### 5.4 `RAGPipeline`

Tres operaciones:
- `search(query, top_k, namespace, filters)` — embed + query
- `rerank(query, matches, llm, top_k)` — 1 call Claude Haiku → array de N floats → combina 0.7*rerank + 0.3*vector
- `format_context(matches, max_repos)` — dedupe por repo_id, formatea como markdown para LLM

El rerank robust-by-default: si parseo del array falla, fallback al ranking vectorial.

### 5.5 `RedisCache`

Helpers de dominio sobre `redis.asyncio`:
- `get_sync_status() / set_sync_status()`
- `get_conversation() / append_to_conversation() / delete_conversation()`
- `list_conversation_ids()` — usa SCAN MATCH (NO `KEYS`, que bloquea Redis)
- `get_json() / set_json()` con TTL

Constantes:
```python
DEFAULT_CHAT_TTL = 86400    # 24h
DEFAULT_SYNC_TTL = 3600     # 1h
MAX_CHAT_TURNS = 20
```

### 5.6 `AsyncRateLimiter` + `with_retry`

Ver [`ARCHITECTURE.md`](ARCHITECTURE.md#46-rate-limiter-token-bucket--with_retry-separados).

```python
limiter = AsyncRateLimiter(rate=75, period=60.0)  # 75 req/min
await limiter.acquire()  # bloquea hasta que haya un token

result = await with_retry(
    lambda: some_call(),
    max_retries=3,
    base_delay=2.0,
    retry_on=(httpx.HTTPError, TimeoutError),
    on_retry=lambda attempt, e: logger.warning(...),
)
```

### 5.7 `ObsidianClient`

Dos transports con fallback automático:
- `api_token` → HTTPS bearer al plugin Local REST API
- `vault_path` → escritura directa al filesystem

Si ambos están presentes, API es primary, FS es fallback. Si la API truena, escribe al disco igual.

Helpers puros para markdown:
```python
ObsidianClient.slugify("owner/repo")           # "owner__repo"
ObsidianClient.build_frontmatter({"key": v})   # YAML
ObsidianClient.wikilink("target", "alias")     # "[[target|alias]]"
ObsidianClient.yaml_value(["a", "b"])          # "[a, b]"
```

---

## 6 · Worker pipeline (offline)

Pipeline de 6 fases, todo en `app/worker/`. Ver [`ARCHITECTURE.md`](ARCHITECTURE.md#31-flujo-de-ingestion).

### 6.1 Resilience garantizada

Las características que permiten correr 1973 repos × ~5 calls externas cada uno = ~10k+ puntos de falla:

| Mecanismo | Dónde |
|---|---|
| Rate limit GitHub 75 req/min | `GitHubFetcher._get` |
| Rate limit Anthropic/OpenAI vía SDK | Retry on httpx errors |
| Exponential backoff | `with_retry(max_retries=3, base_delay=2.0)` |
| Retry on 429/5xx GitHub | Wrappea HTTPStatusError manualmente |
| LLM JSON retry con prompt reforzado | `LLMClient._parse_llm_json` |
| Per-repo isolation | `try` por repo en el orchestrator |
| Progress to Redis | `_report(status, processed, total, current_repo)` |
| Sync log persistente | tabla `sync_log` con error_message |
| Cleanup garantizado | `finally` cierra http_client + cache |

### 6.2 Tunables

| Parámetro | Default | Dónde |
|---|---|---|
| `DEFAULT_RATE_PER_MINUTE` | 75 | `github_fetcher.py` |
| `max_retries` per-repo | 2 | `ingestion.py` |
| `min_similarity` para relation | 0.75 | `relation_builder.py` |
| `top_k` neighbors candidates | 20 | `relation_builder.py` |
| `EXTERNAL_HEALTH_TTL_SECONDS` | 60 | `sync_service.py` |
| `MAX_KEY_FILES` por repo | 5 | `github_fetcher.py` |
| Truncate README a | 8000 chars | `llm.py` |

### 6.3 CLI

```bash
python -m app.worker.cli --full
# o
python -m app.worker.cli       # incremental
```

Esto es equivalente a `POST /api/sync/trigger` pero síncrono y sin pasar por FastAPI. Útil para batch jobs y cron.

---

## 7 · Modelos de datos

Ver [`DATA.md`](DATA.md) para el schema completo. En breve:

```
repos             ← starred repo metadata (1973 filas)
repo_profiles     ← LLM-generated profile (1 por repo)
repo_relations    ← edges del grafo (~8k filas tras ingestión completa)
project_ideas     ← ideas generadas por /suggest
reports           ← publicaciones generadas
sync_log          ← auditoría de cada sync
```

---

## 8 · Logging

Configurado en lifespan:
```python
logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s · %(levelname)-7s · %(name)s · %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
# Silenciar libs ruidosas
for noisy in ("httpx", "httpcore", "anthropic", "openai"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
```

Esto evita que tokens API aparezcan en logs (httpx imprime URLs completas en DEBUG).

---

## 9 · Tests

```bash
cd backend
python -m pytest tests/
```

Cobertura intencional (no 100%):
- `test_rate_limiter.py` — token bucket + with_retry (5 tests)
- `test_rag.py` — format_context dedup + repo_ids order (4 tests)
- `test_llm_json_parsing.py` — fence stripping + retry + validation (5 tests con FakeAnthropic)

Más detalles en [`DEVELOPMENT.md`](DEVELOPMENT.md#tests).

---

## 10 · Recetas comunes

### Agregar un nuevo endpoint

1. Define el método en el service existente o crea uno nuevo
2. Agrega el router en `app/api/` (debe ser thin: parsear params, llamar service)
3. Registralo en `app/main.py` si es un router nuevo
4. Agrega un test del service

### Agregar una nueva categoría de profile

1. Edita el prompt en `app/core/llm.py` (`CLASSIFY_REPO_PROMPT`)
2. Reprocesa: marca repos como `pending` y corre `python -m app.worker.cli` (no `--full`, no re-fetchea)

### Agregar un campo al schema

1. Edita `app/models/schemas.py`
2. `alembic revision --autogenerate -m "add field"` (requiere DB activa)
3. Verifica el migration generado
4. `alembic upgrade head`
5. Refleja el campo en services y types frontend si aplica

### Cambiar el modelo de Claude

Solo cambia el valor de la env var: `LLM_MODEL_FAST=claude-haiku-4-5-...`. No requiere cambios en código.
