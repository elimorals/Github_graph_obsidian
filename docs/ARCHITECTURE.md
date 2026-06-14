# Arquitectura

Documento de referencia sobre cómo está construido Stargraph: las piezas, sus responsabilidades, cómo fluyen los datos, y las decisiones técnicas que dieron forma al sistema.

> **Resumen en una línea**: un pipeline de ingestión enriquece tus repos starred con IA, los indexa en un grafo (Postgres) y en vectores (Pinecone), y los expone a través de una API que un frontend conversa, dibuja y reporta.

---

## 1 · Vista general

```
                                          ┌──────────────────────────┐
                                          │  GitHub Stars API        │
                                          └────────────┬─────────────┘
                                                       │ (poll, paginado)
                                                       ▼
        ┌────────────────────────────────────────────────────────────────────┐
        │  Worker / IngestionOrchestrator (app/worker/ingestion.py)         │
        │                                                                   │
        │  Fetch → Extract → Classify → Embed → Index → Relate              │
        │     │        │         │        │       │       │                 │
        │     ▼        ▼         ▼        ▼       ▼       ▼                 │
        │  httpx   ContentExtr Claude OpenAI  Pinecone  Claude              │
        │           +file tree  Haiku  embed.  3 ns     Sonnet              │
        └─────────────────────────────┬────────────────────────────────────┘
                                      │
                ┌─────────────────────┼─────────────────────┐
                ▼                     ▼                     ▼
        ┌──────────────┐      ┌──────────────┐     ┌──────────────┐
        │ PostgreSQL   │      │  Pinecone    │     │   Redis      │
        │ Metadata,    │      │  3 namespaces│     │  Sync state, │
        │ profiles,    │      │  identity/   │     │  chat memory,│
        │ relations,   │      │  content/    │     │  health TTL  │
        │ reports      │      │  integration │     │              │
        └──────┬───────┘      └──────┬───────┘     └──────┬───────┘
               └─────────────┬───────┴──────────────┬─────┘
                             ▼                      ▼
                  ┌──────────────────────────────────────────────┐
                  │  FastAPI (app/main.py + 6 routers)           │
                  │                                              │
                  │  chat · graph · repos · reports · sync ·     │
                  │  obsidian                                    │
                  └──────────────────────┬───────────────────────┘
                                         │ HTTP + SSE
                                         ▼
                  ┌──────────────────────────────────────────────┐
                  │  Next.js 15 frontend (Celestial Cartography) │
                  │                                              │
                  │  7 páginas + 3 stores Zustand + api.ts       │
                  └──────────────────────────────────────────────┘
                                         │
                                         ▼
                  ┌──────────────────────────────────────────────┐
                  │  Obsidian vault (opcional, bidireccional)    │
                  │  Local REST API + filesystem fallback        │
                  └──────────────────────────────────────────────┘
```

---

## 2 · Componentes y responsabilidades

### 2.1 Worker (`backend/app/worker/`)

Pipeline de 6 fases, cada una en un archivo:

| Archivo | Responsabilidad |
|---|---|
| `github_fetcher.py` | Paginar `/user/starred`, leer README + tree + key files. Rate-limited (75 req/min) + retry en 429/5xx |
| `content_extractor.py` | Combinar README + key files en `raw_content` y enviar a Claude Haiku para clasificar |
| `embedding_generator.py` | Construir 3 textos por repo (identity, content, integration) y upsertar a Pinecone |
| `relation_builder.py` | Para cada repo: vector search top-K, filtrar por similarity > 0.75, clasificar la relación con Claude Sonnet |
| `ingestion.py` | Orquesta las 6 fases. Reporta progreso a Redis. Retry per-repo isolation |
| `cli.py` | Entry point: `python -m app.worker.cli --full` |

### 2.2 API (`backend/app/api/`)

Seis routers thin que solo orquestan y delegan a services. Cada router montado bajo `/api`:

```
app/api/
├── chat.py       → POST /chat (SSE), /chat/query, /chat/suggest, /chat/conversations
├── graph.py      → GET /graph, /graph/clusters, /graph/repo/{id}/neighbors
├── repos.py      → GET /repos (search+filter+sort), /repos/{id}
├── reports.py    → POST /reports/generate (SSE), GET /reports[/{id}], /export
├── sync.py       → GET /sync/status, /stats, /health · POST /sync/trigger
└── obsidian.py   → POST /export-repo, /export-all, /export-report, /sync-notes
```

Para más detalle ver [`API.md`](API.md).

### 2.3 Services (`backend/app/services/`)

La lógica de dominio. Los routers nunca tocan Pinecone/SDK directamente — siempre pasan por un service:

| Service | Qué hace |
|---|---|
| `ChatService` | Chat RAG con re-rank Claude, query vectorial, sugerir proyectos. Maneja conversation history en Redis |
| `GraphService` | Construir nodos + aristas para Cytoscape. Clusters por categoría. BFS para vecinos |
| `ReposService` | Listado plano con búsqueda ILIKE + filtros + sort + paginación. Detalle por id |
| `ReportService` | Generación streaming Claude Opus, listado, detalle, export markdown/html |
| `SyncService` | Status, stats agregadas, health checks reales (Pinecone/GitHub/Anthropic/OpenAI cached 60s) |
| `ObsidianService` | Export repos como notas + frontmatter + wikilinks, export reports, indexar notas usuario al RAG |

### 2.4 Core (`backend/app/core/`)

Clientes y abstracciones reusables, agnósticas al endpoint:

```
app/core/
├── llm.py            LLMClient — Anthropic SDK. classify_repo/relation + complete/stream + _parse_llm_json (retry 3x con prompt reforzado)
├── embeddings.py     EmbeddingsClient — OpenAI text-embedding-3-large 3072 dims
├── vector_store.py   VectorStoreClient — Pinecone upsert/query/delete con namespace
├── rag.py            RAGPipeline — embed query → search → rerank (Claude Haiku) → format_context
├── cache.py          RedisCache — sync status, conversation history, SCAN para listing
├── rate_limiter.py   AsyncRateLimiter (token bucket) + with_retry (exp backoff)
└── obsidian.py       ObsidianClient — REST API + filesystem fallback
```

### 2.5 AppState (`backend/app/dependencies.py`)

Singleton instanciado en el lifespan de FastAPI. Contiene **todos** los clients ya configurados. Los routers lo consumen vía `Depends(get_app_state)`.

Esto evita reconstruir clientes (httpx, anthropic, redis, pinecone) en cada request y permite testear inyectando un mock.

### 2.6 Frontend (`frontend/src/`)

```
src/
├── app/             7 rutas (App Router) + 5 error.tsx boundaries
├── components/      shared (sidebar, header, toaster, palette, theme), por-página (chat, graph, reports)
├── lib/
│   ├── api.ts       12 funciones + SSE parser manual + adapters (categories[] → category, etc.)
│   ├── stores/      chat, graph, report, toast (Zustand)
│   ├── graph-export.ts
│   └── utils.ts     cn()
└── types.ts         Tipos compartidos
```

Para más detalle ver [`FRONTEND.md`](FRONTEND.md).

---

## 3 · Data flow

### 3.1 Flujo de ingestión

```
1. Usuario → POST /api/sync/trigger?incremental=true
2. SyncService verifica que no haya otro sync corriendo (Redis lock)
3. IngestionOrchestrator.run_sync() arranca en background_task
4. Por cada página de /user/starred:
   - rate_limiter.acquire()  ← bloquea hasta tener token
   - httpx.get  + retry en 429/5xx
   - Upsert metadata en tabla `repos`
5. Por cada repo con sync_status='pending':
   - ContentExtractor: fetch README + tree + key files → raw_content
   - LLMClient.classify_repo: 1 call Claude Haiku → profile JSON
   - EmbeddingsClient.generate × 3 (identity, content, integration)
   - VectorStoreClient.upsert × 3 namespaces
   - Persist RepoProfile
   - sync_status='done'
   - Reporta progreso a Redis cada repo (UI refresca cada 5s)
6. Por cada repo procesado:
   - RelationBuilder: vector search top-20 en namespace 'integration'
   - Para cada par con score>0.75: classify_relation con Claude Sonnet
   - Persist RepoRelation
7. Marca SyncLog completado, libera Redis lock
```

**Tiempo estimado para 1973 repos**: 4-6 horas, dominado por GitHub rate limit + LLM latency.

**Costo estimado**: $30-55 USD (1973 × Haiku classify + 30k embedding tokens + ~3000 Sonnet relations).

### 3.2 Flujo de chat

```
1. Frontend → POST /api/chat con {message, conversation_id?}
2. ChatService.chat() genera o reutiliza conversation_id
3. RAG search:
   - embeddings.generate([message])
   - vector_store.query(namespace='identity', top_k=30)
4. RAG rerank:
   - 1 call Claude Haiku con los 30 candidatos
   - Parsing del array de scores [0.0-1.0]
   - Combinar: 0.7*rerank + 0.3*vector
   - Top 10
5. cache.get_conversation(conv_id) → history
6. Build messages: history + new user message
7. llm.stream() → async generator de chunks
8. SSE response (sse_starlette EventSourceResponse)
9. Frontend lee con fetch+getReader, append a store
10. Al final: **persistencia dual** — `ChatService` escribe los dos mensajes en Postgres (`conversations` + `conversation_messages`) **y** cachea en Redis con TTL 24h. Un flush de Redis ya no pierde historial porque la DB es source-of-truth; Redis solo acelera el read del último turno.
```

### 3.3 Flujo de reports

Similar a chat pero:
- Recupera top-50 (no 10) para más cobertura
- Usa Claude Opus (model_heavy)
- Persist en tabla `reports` al final del stream
- Export markdown/html bajo demanda

### 3.4 Flujo Obsidian export

```
1. POST /api/obsidian/export-repo/{id}
2. ObsidianService consulta Repo + Profile + Relations
3. Render: frontmatter (yaml) + summary + capabilities + wikilinks a vecinos
4. ObsidianClient.put_note(path, content):
   a. Si API token: PUT https://127.0.0.1:27124/vault/{path}
   b. Si vault_path: escribir directo al filesystem
5. Si ambos: API es primary, FS es fallback
```

---

## 4 · Decisiones técnicas clave

### 4.1 ¿Por qué 3 namespaces en Pinecone?

Un solo embedding por repo es suficiente para una primera demo, pero pierde precisión en queries específicas. Tres espacios separados:

| Namespace | Texto que se embebe | Mejor para |
|---|---|---|
| `identity` | summary + categories + technologies | "qué es X" |
| `content` | README + key files | "cómo funciona X" |
| `integration` | capabilities + integration points + use cases | "qué se conecta con X" |

El relation builder usa el namespace `integration` específicamente porque busca repos que **se integran**, no repos que se parecen.

### 4.2 ¿Por qué tres tiers de Claude?

| Tier | Modelo | Uso | Por qué |
|---|---|---|---|
| Fast | Haiku 4.5 | classify_repo, rerank | 1973 calls × $0.25/Mtok input — barato |
| Default | Sonnet 4.6 | classify_relation, chat | Calidad razonable a costo medio |
| Heavy | Opus 4.6 | reports | 4-10 reports/mes; calidad importa |

### 4.3 ¿Por qué FastAPI + SSE en lugar de WebSockets?

Stargraph es read-mostly. El único caso bidireccional es el chat, donde:
- Cliente envía 1 request
- Servidor stream-respond

SSE encaja perfecto y se proxea trivialmente (Next.js rewrites). WebSockets requeriría reconexión, ping/pong, y proxy más complejo. No vale la pena.

### 4.4 ¿Por qué SSE sobre POST (no EventSource)?

`EventSource` nativo del browser solo soporta GET. El chat necesita enviar body (message + filters), entonces:
- POST con `Accept: text/event-stream`
- `fetch().body.getReader()` + parser SSE manual (45 líneas en `api.ts`)

Más código que `EventSource` pero correcto. La alternativa (encodear todo en query string) es frágil.

### 4.5 ¿Por qué adapter layer en `api.ts`?

El backend devuelve shapes ricos (`categories[]`, `{nodes, edges}` para neighbors). El frontend ya estaba escrito esperando shapes más simples (`category` singular, `{neighbors: [{repo, relation}]}`).

Dos opciones:
- (a) Cambiar el backend → rompe semántica (un repo SÍ tiene múltiples categorías)
- (b) Adapter en `api.ts` → backend keeps semantics, frontend gets ergonomics

Elegido (b). Reglas:
- Si el cambio es trivial (renombrar/aplanar) → hacerlo en backend
- Si es transformación estructural → adapter en cliente

### 4.6 Rate limiter token-bucket + with_retry separados

Ortogonales:
- `AsyncRateLimiter` previene que tú satures la API
- `with_retry` reacciona cuando la API truena por sí sola (transient errors)

Mezclarlos en una sola abstracción es confuso. Separarlos deja cada uno con responsabilidad clara.

### 4.7 RAG re-rank: 1 call para N candidatos

Naive: N calls a Claude (una por candidato) para puntuar relevance. ~30× más lento y caro.

En vez de eso: 1 call con todos los candidatos en el prompt, devuelve un array `[0.92, 0.15, ...]` con N floats. Más robusto a fallos (fallback a vector score si el rerank falla parseando).

### 4.8 Resilience del worker

Diseñado para sobrevivir 1973 repos × 5+ llamadas externas cada uno = ~10k+ puntos de falla:

- **Per-repo isolation**: una falla no aborta el batch
- **Token bucket** rate limiter por servicio
- **Exponential backoff** retry con tipos de excepción configurables
- **Progress tracking** a Redis cada iteración → UI muestra dónde va
- **LLM JSON validation** con retry y prompt reforzado
- **Sync log** persistente con error_message

### 4.9 Obsidian: dos transports

Por qué soportar tanto Local REST API como filesystem:
- **REST API solo**: requiere Obsidian abierto. Si está cerrado, falla.
- **FS solo**: las notas no aparecen vivas en Obsidian hasta que reabras.
- **Ambos con fallback**: si Obsidian está abierto, vives la magia; si no, exportas al disco igual.

### 4.10 Prompt caching de Anthropic

Cada `complete()` / `stream()` que envíe un system prompt >= 4096 chars lo envuelve automáticamente con `cache_control: {type: "ephemeral"}`. Anthropic deja cachear hasta 5 minutos el prefijo del system, lo que en chat conversacional (donde el system describe la persona + instrucciones + few-shot) significa **~90% de ahorro de input tokens** en turnos repetidos.

Implementado en `LLMClient`:
- Wrapping transparente: el caller no cambia
- Stats acumulados en `llm._cache_stats` (`cache_creation_input_tokens`, `cache_read_input_tokens`, `input_tokens`)
- Método público `llm.cache_stats()` para inspección + dashboards futuros

Combina bien con timeouts explícitos (`asyncio.wait_for`) en cada call: 60s classify, 30s complete, 180s stream, 30s embeddings. Cualquier llamada que se quede colgada por un SDK indolente revienta predecible.

### 4.11 Pull annotations from Obsidian (cierra el loop)

Antes era opcional + manual (`POST /api/obsidian/sync-notes`). Ahora, después de procesar cada repo en el worker, `IngestionOrchestrator._index_obsidian_annotations(repo)` llama a `ObsidianService.pull_annotations`, lee la sección `## Notes` de la nota correspondiente y embebe ese texto al namespace `obsidian` con id `obsidian:annotation:{repo.id}`.

Solo se ejecuta si `obsidian.enabled` (es decir, si hay `OBSIDIAN_API_TOKEN` o `OBSIDIAN_VAULT_PATH`). Esto cierra el loop bidireccional sin que el usuario tenga que recordar disparar nada: lo que escribes en Obsidian aparece en el chat la próxima vez que corres `/api/sync/trigger`.

### 4.12 Cancel sync en curso

El worker chequea una flag Redis `sync:cancel` entre repos. Si está `true`, `IngestionOrchestrator._check_cancel()` marca el `SyncLog` con `status='cancelled'` y sale limpio (sin abortar el repo en curso a medias). El endpoint `POST /api/sync/cancel` lo dispara, y la UI muestra un botón "Cancel ✕" cuando `isRunning`.

### 4.13 Cleanup de repos desestrellados

Cuando desestrellás un repo en GitHub, la API ya no lo devuelve, pero seguía vivo en tu catálogo. `IngestionOrchestrator._reconcile_removed()` compara el set de starred actuales contra la DB, marca los faltantes con `removed=True` (los services ya filtran por `removed=False`). Se activa con `reconcile_removed=True` en `run_sync()`, vía CLI flag `--reconcile`, o query param `?reconcile_removed=true` en el trigger.

---

## 5 · Modelo de seguridad

- **CORS strict** desde env (default `localhost:3000`, no `*`)
- **API keys** solo en `.env`, nunca en código
- **Logger** silencia httpx/anthropic/openai en INFO para no filtrar tokens
- **TLS verification** ON por default. Solo OFF para hosts loopback (sin MITM surface)
- **Rate limit por IP** vía `slowapi` (`app/core/rate_limit_api.py`): chat 30/min, query 60/min, suggest 10/min, generate report 5/min, sync trigger 5/min, list repos 120/min, default 200/min
- **Body size limits** vía Pydantic `Field(max_length=)`: chat message 4000 chars, query 1000, suggest goal 500, repo_ids min 1 max 50, focus_areas hasta 10 × 200 chars
- **Sentry** out-of-the-box: si `SENTRY_DSN` está set, `configure_sentry()` inicializa `FastApiIntegration` + `LoggingIntegration` (no requiere cambios manuales en `main.py`)
- **Validación de Pinecone dims al boot**: el lifespan llama `validate_pinecone_dims()` y loguea ERROR si la dimensión del index no matchea `settings.embedding_dimensions` (no crashea — solo avisa antes de que algo salga raro)
- **No hay autenticación de usuarios**: es app single-user local. Si la deployas pública, agrega auth antes

Ver [`DEPLOYMENT.md`](DEPLOYMENT.md#hardening) para producción.

---

## 6 · Decisiones de UI

El sistema visual "Celestial Cartography" (atlas astronómico editorial) es una decisión consciente contra el AI-slop genérico (Inter + purple gradients). Ver [`FRONTEND.md`](FRONTEND.md) para el sistema completo.

Vocabulario editorial:
- Dashboard → Observatory
- Chat → Discourse
- Graph → Constellations
- Repos → Library
- Reports → Publications
- Sync → Telemetry
- Obsidian → Vault
