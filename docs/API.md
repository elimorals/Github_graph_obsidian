# API Reference

Referencia completa de todos los endpoints HTTP que expone el backend FastAPI.

**Base URL en desarrollo**: `http://localhost:8000`
**Base URL desde el frontend**: relativa, `/api/*` (proxiado por Next.js a 8000 via `next.config.ts`)
**Swagger automático**: `http://localhost:8000/docs` (interactivo)

> Todos los body son `Content-Type: application/json` salvo donde se indique.
> SSE responses tienen `Content-Type: text/event-stream`.

---

## Índice

- [Sync](#sync) — `/api/sync/*`
- [Chat](#chat) — `/api/chat/*`
- [Graph](#graph) — `/api/graph/*`
- [Repos](#repos) — `/api/repos/*`
- [Reports](#reports) — `/api/reports/*`
- [Obsidian](#obsidian) — `/api/obsidian/*`

---

## Sync

### `GET /api/sync/health`

Health check del backend. Cachea probes externos 60s.

**Response 200**:
```json
{
  "status": "ok",
  "db": "ok",
  "redis": "ok",
  "pinecone": "ok",
  "github": "ok",
  "anthropic": "ok",
  "openai": "ok",
  "github_rate_remaining": 4892,
  "checks": { "database": "ok", "redis": "ok" }
}
```

Valores posibles para `status`: `ok`, `degraded`. Para cada servicio: `ok`, `error`, `not measured`.

---

### `GET /api/sync/status`

Estado del último sync + sync en curso (si lo hay).

**Response 200**:
```json
{
  "status": "running",
  "repos_added": 12,
  "repos_updated": 3,
  "repos_removed": 0,
  "started_at": "2026-06-13T15:32:00+00:00",
  "finished_at": null,
  "error_message": null,
  "latest": { "id": "...", "status": "completed", ... },
  "current": {
    "status": "processing",
    "processed": 847,
    "total": 1973,
    "current_repo": "anthropics/anthropic-sdk-python"
  }
}
```

Estados posibles: `idle`, `starting`, `fetching`, `processing`, `relating`, `completed`, `failed`.

---

### `GET /api/sync/stats`

Agregados de la DB para el Dashboard.

**Response 200**:
```json
{
  "total_repos": 1973,
  "categories_count": 18,
  "relations_count": 8420,
  "ideas_count": 12,
  "repos_total": 1973,
  "profiles_total": 1968,
  "relations_total": 8420,
  "sync_status_counts": { "pending": 0, "done": 1968, "error": 5 },
  "top_languages": [
    {"language": "Python", "count": 412},
    {"language": "TypeScript", "count": 287}
  ]
}
```

---

### `POST /api/sync/trigger?incremental=true&reconcile_removed=false`

Lanza ingestión en background. Rate-limited a **5/min** por IP.

**Query**:
- `incremental` (bool, default `true`). `false` = full re-sync.
- `reconcile_removed` (bool, default `false`). Si `true`, compara starred actuales vs DB y marca `removed=True` los que ya no estén starreados (soft-delete). Los services filtran por `removed=False`, así que desaparecen del catálogo sin perder histórico.

**Response 200**:
```json
{ "status": "triggered", "incremental": true, "reconcile_removed": false }
```

Si ya hay otro sync corriendo:
```json
{ "status": "already_running" }
```

---

### `POST /api/sync/cancel`

Cancela el sync en curso (si lo hay). Implementado vía flag Redis `sync:cancel` que el worker chequea entre repos. El sync sale limpio (no corrompe el repo en proceso), marca el `SyncLog` con `status='cancelled'`. Rate-limited a **5/min**.

**Response 200**:
```json
{ "status": "cancelling" }
```

Si no había sync corriendo:
```json
{ "status": "idle" }
```

---

## Chat

### `POST /api/chat`

Chat conversacional con RAG. **Streaming SSE**. Rate-limited a **30/min** por IP.

**Body**:
```json
{
  "message": "What ML serving frameworks do I have starred?",
  "conversation_id": null,
  "filters": null,
  "use_rerank": true
}
```

`conversation_id` puede ser `null` (genera uno nuevo) o el UUID de una conversación previa para continuarla.

`message` está limitado a **4000 chars** (Pydantic `Field(max_length=4000)`); excederlo devuelve 422.

`use_rerank` (default `true`): si `false`, el backend salta el rerank Claude y usa directamente top-10 del vector search. Más rápido y barato, pero menos preciso. Útil para queries ya muy específicas o para comparar calidad.

Los dos mensajes se persisten en Postgres (`conversations` + `conversation_messages`) además de cachearse en Redis — la conversación sobrevive a `redis-cli FLUSHALL`.

**Response** (`text/event-stream`):
```
event: message
data: {"text": "Based on your stars,", "conversation_id": "abc-123"}

event: message
data: {"text": " you have several", "conversation_id": "abc-123"}
...
```

Frontend consume con `fetch().body.getReader()` y un parser SSE manual.

**Errores comunes**:
- LLM falla → un evento final con `text: "Error: ..."`
- Conexión cae → el cliente detecta `done` antes de tiempo

---

### `POST /api/chat/query`

Búsqueda vectorial directa, sin generación. Rate-limited a **60/min** por IP.

**Body**:
```json
{
  "query": "vector databases",
  "top_k": 20,
  "namespace": null,
  "filters": null
}
```

`query` máximo **1000 chars**.

`namespace` puede ser `identity` (default), `content`, `integration`.

**Response 200**:
```json
{
  "results": [
    {
      "id": "uuid",
      "full_name": "pinecone-io/pinecone-python-client",
      "description": "...",
      "language": "Python",
      "stars": 1234,
      "summary": "...",
      "categories": ["Database", "AI/ML"],
      "technologies": ["FastAPI", "gRPC"],
      "score": 0.847
    }
  ]
}
```

---

### `POST /api/chat/suggest`

Genera 3-5 ideas de proyectos combinando los repos dados. Persiste cada idea en `project_ideas`. Rate-limited a **10/min** por IP.

**Body**:
```json
{
  "repo_ids": ["uuid-1", "uuid-2", "uuid-3"],
  "goal": "Build a tool for X"
}
```

Límites: `repo_ids` min 1 / max 50 items; `goal` máximo 500 chars.

**Response 200**:
```json
{
  "ideas": [
    {
      "title": "Conversational SQL playground",
      "description": "...",
      "category": "Web app",
      "feasibility_score": 0.8,
      "innovation_score": 0.6,
      "detailed_plan": "..."
    }
  ]
}
```

---

### `GET /api/chat/conversations?search=...&limit=20&offset=0`

Lista paginada de threads de chat persistidos en Postgres.

**Query params**:
- `search` (str, opcional) — ILIKE en `conversations.title` + `conversation_messages.content` (matchea cualquier mensaje de la conversación)
- `limit` (int, default 20)
- `offset` (int, default 0)

**Response 200**:
```json
{
  "items": [
    {
      "id": "abc-123",
      "first_message": "What ML frameworks...",
      "last_role": "assistant",
      "last_message_preview": "Looking at your stars,...",
      "message_count": 6,
      "updated_at": "2026-06-13T15:32:00+00:00"
    }
  ],
  "total": 47,
  "limit": 20,
  "offset": 0,
  "has_more": true
}
```

Ordenado por `updated_at` desc. La UI usa "Load more" para acumular páginas.

---

### `GET /api/chat/conversations/{conversation_id}`

Recupera mensajes completos de una conversación.

**Response 200**:
```json
{
  "id": "abc-123",
  "messages": [
    { "role": "user", "content": "..." },
    { "role": "assistant", "content": "..." }
  ]
}
```

---

### `DELETE /api/chat/conversations/{conversation_id}`

Borra una conversación de Redis (no afecta DB porque chats no se persisten en Postgres).

**Response 200**: `{ "status": "deleted", "id": "abc-123" }`

---

## Graph

### `GET /api/graph`

Construye nodos + aristas para Cytoscape, filtrable.

**Query params**:
- `category` (str, opcional) — filtra por categoría exacta
- `language` (str, opcional) — filtra por lenguaje
- `min_strength` (float, default 0.5) — corta aristas débiles
- `limit` (int, default 500) — máximo de nodos (top stars desc)

**Response 200**:
```json
{
  "nodes": [
    {
      "id": "uuid",
      "label": "owner/repo",
      "language": "Python",
      "stars": 1234,
      "categories": ["AI/ML"],
      "technologies": ["..."],
      "summary": "...",
      "complexity": "intermediate"
    }
  ],
  "edges": [
    {
      "source": "uuid-a",
      "target": "uuid-b",
      "type": "complementary",
      "strength": 0.82,
      "reasoning": "shared dependency on FastAPI"
    }
  ]
}
```

Tipos de `relation_type`: `complementary`, `alternative`, `builds_on`, `integrates_with`.

---

### `GET /api/graph/clusters`

Agrupa repos por su primera categoría.

**Response 200**:
```json
{
  "clusters": [
    {
      "category": "AI/ML",
      "size": 287,
      "repos": [{"id": "uuid", "name": "owner/repo"}, ...]
    }
  ]
}
```

Ordenado por `size` desc. Cada cluster contiene hasta 50 repos.

---

### `GET /api/graph/repo/{repo_id}/neighbors`

BFS desde un repo, devuelve subgrafo inducido.

**Query params**:
- `depth` (int 1-2, default 1)
- `min_strength` (float, default 0.3)

**Response 200**: mismo shape que `/api/graph` pero `nodes[].is_root: true` en el repo raíz.

---

## Repos

### `GET /api/repos`

Catálogo plano paginable. Rate-limited a **120/min** por IP.

**Query params**:
- `search` (str) — ILIKE en full_name, description, summary
- `category` (str)
- `language` (str)
- `sync_status` (enum, opcional): `pending` | `done` | `error` — filtra por estado del worker
- `sort` (enum, default `stars`): `stars` | `name` | `recent` | `starred`
- `order` (enum, default `desc`): `asc` | `desc`
- `limit` (int 1-200, default 50)
- `offset` (int, default 0)

**Response 200**:
```json
{
  "items": [
    {
      "id": "uuid",
      "full_name": "owner/repo",
      "description": "...",
      "language": "Python",
      "stars": 1234,
      "forks": 56,
      "topics": ["llm", "agents"],
      "starred_at": "2025-08-12T...",
      "pushed_at": "2026-06-01T...",
      "summary": "...",
      "categories": ["AI/ML"],
      "category": "AI/ML",
      "technologies": ["..."],
      "complexity": "intermediate",
      "sync_status": "done"
    }
  ],
  "total": 1973,
  "limit": 50,
  "offset": 0,
  "has_more": true
}
```

---

### `GET /api/repos/{repo_id}`

Ficha completa de un repo incluyendo perfil y conteo de relaciones.

**Response 200**: incluye todos los campos de list + `license`, `created_at`, `last_synced_at`, `capabilities`, `integration_points`, `use_cases`, `model_used`, `relation_count`.

**Error 404**: `{ "detail": "Repo not found" }`

---

### `POST /api/repos/{repo_id}/reprocess`

Marca el repo como `sync_status='pending'` y dispara un `BackgroundTask` que corre `_process_repo` (re-clasifica + re-embebe) y `_build_relations_for` (recomputa aristas). Útil cuando cambiaste el prompt de classify o cuando el repo tuvo un README muy raro.

**Response 200**:
```json
{ "status": "queued", "id": "uuid" }
```

**Error 404**: `{ "detail": "Repo not found" }`

La UI lo expone como botón "Reprocess ↻" en `/repos/[id]`.

---

### `GET /api/repos/export?format=csv`

Descarga el catálogo entero como archivo. Streaming response (`StreamingResponse`) para no cargar todo en memoria.

**Query params**:
- `format` (enum, default `csv`): `csv` | `json`
- `search`, `category`, `language`, `sync_status` — mismos filtros que `GET /api/repos`

**Response 200**:
- `csv`: `Content-Type: text/csv` + `Content-Disposition: attachment; filename="stargraph-repos.csv"`. Headers en la primera fila (id, full_name, description, language, stars, category, technologies, summary, etc.).
- `json`: `application/json`, array `[ { ... }, ... ]`.

La UI expone esto como dropdown "Export ↓" en `/repos`.

---

## Reports

### `POST /api/reports/generate`

Genera reporte streaming. **SSE**. Rate-limited a **5/min** por IP (es la operación más cara — Opus).

**Body**:
```json
{
  "type": "full_landscape",
  "filters": null,
  "focus_areas": ["AI/ML", "Rust"]
}
```

Tipos: `full_landscape`, `project_ideas`, `tech_stack_combos`, `gap_analysis`.

`focus_areas` máximo **10 strings × 200 chars** cada una.

**Response** (SSE):
```
event: message
data: {"text": "# Tonight's Catalogue\n\n", "report_id": "uuid-pending"}
event: message
data: {"text": "## AI/ML Tools\n\n", "report_id": "uuid-final"}
...
```

Al finalizar el report se persiste en DB con su UUID.

---

### `GET /api/reports`

Lista publicaciones.

**Response 200**: array de
```json
[
  {
    "id": "uuid",
    "title": "Tonight's Catalogue: AI/ML Landscape",
    "report_type": "full_landscape",
    "created_at": "2026-06-13T15:32:00+00:00",
    "preview": "Primeros 300 caracteres..."
  }
]
```

Ordenado desc, máximo 100.

---

### `GET /api/reports/{report_id}`

Reporte completo.

**Response 200**: incluye `content` completo + `filters`.

---

### `GET /api/reports/{report_id}/export?format=md|html`

Descarga el reporte como archivo.

**Query**: `format` enum `md` (default) | `html`.

**Response 200**: bytes con `Content-Disposition: attachment`.
- `md`: el markdown crudo.
- `html`: documento standalone con Fraunces + IBM Plex desde Google Fonts y estilos Celestial Cartography embebidos.

---

## Obsidian

> Todos requieren `OBSIDIAN_API_TOKEN` o `OBSIDIAN_VAULT_PATH` configurados; si no, devuelven 503.

### `GET /api/obsidian/health`

Estado de conexión.

**Response 200**:
```json
{
  "enabled": true,
  "transport": "api+fs",
  "root_folder": "Stargraph",
  "ping": {
    "status": "ok",
    "transport": "api+fs",
    "version": "3.0.0"
  }
}
```

Valores `transport`: `api`, `fs`, `api+fs`, `none`.

---

### `POST /api/obsidian/export-repo/{repo_id}`

Escribe `<root>/Repos/owner__name.md` con frontmatter + summary + capabilities + wikilinks a repos relacionados.

**Response 200**:
```json
{ "status": "ok", "path": "Stargraph/Repos/anthropics__sdk.md", "related_count": 7 }
```

---

### `POST /api/obsidian/export-all-repos?limit=N`

Bulk export. Idempotente.

**Response 200**:
```json
{ "status": "ok", "exported": 1965, "errors": 8, "total": 1973 }
```

---

### `POST /api/obsidian/export-report/{report_id}`

Escribe `<root>/Reports/YYYY-MM-DD title.md`.

---

### `POST /api/obsidian/sync-notes`

Lee notas de usuario en `<root>/Notes/`, las embebe y upsertea a Pinecone namespace `obsidian`. Salta las que ya son auto-generadas (tienen `stargraph_id:` en frontmatter).

**Response 200**:
```json
{ "status": "ok", "indexed": 14, "skipped": 1965, "found": 1979 }
```

---

## Códigos de error comunes

| Status | Causa |
|---|---|
| 400 | Body o query inválido (Pydantic validation) |
| 404 | Recurso no existe |
| 422 | Body parsea pero falla validación (sort fuera del enum, UUID malformado) |
| 500 | Excepción no manejada — revisa logs del backend |
| 503 | Servicio externo no configurado (Obsidian sin token) |

Todos los errores devuelven:
```json
{ "detail": "Descriptive message" }
```

---

## SSE: cómo consumir desde el cliente

EventSource nativo no sirve porque solo soporta GET. Patrón en `frontend/src/lib/api.ts`:

```ts
const res = await fetch(url, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
  body: JSON.stringify(body),
});
const reader = res.body!.getReader();
const decoder = new TextDecoder();
let buffer = '';
while (true) {
  const { done, value } = await reader.read();
  if (done) break;
  buffer += decoder.decode(value, { stream: true });
  // split by \n\n y parsear `event: ...\ndata: ...`
}
```

Ver `readSSE` en `api.ts` para la implementación completa.

---

## Rate limits

Implementados con `slowapi` (`app/core/rate_limit_api.py`), key = IP del cliente. Si excedés, devuelve 429.

| Endpoint | Límite |
|---|---|
| `POST /api/chat` | 30/min |
| `POST /api/chat/query` | 60/min |
| `POST /api/chat/suggest` | 10/min |
| `POST /api/reports/generate` | 5/min |
| `POST /api/sync/trigger` | 5/min |
| `POST /api/sync/cancel` | 5/min |
| `GET /api/repos` | 120/min |
| Otros endpoints | 200/min (default) |

---

## Body size limits

Definidos con Pydantic `Field(max_length=...)`. Exceder devuelve 422 con detalle del campo.

| Campo | Límite |
|---|---|
| `ChatRequest.message` | 4000 chars |
| `QueryRequest.query` | 1000 chars |
| `SuggestRequest.repo_ids` | min 1, max 50 items |
| `SuggestRequest.goal` | 500 chars |
| `ReportRequest.focus_areas` | max 10 items × 200 chars cada uno |

---

## Versionado y compatibilidad

Stargraph está en `0.1.0`. La API es estable pero no versionada (`/api/v1/*` no existe). Cambios breaking ocurren con cambios de SDK upstream (Anthropic, OpenAI). El frontend mantiene una capa adapter en `api.ts` para absorber diferencias menores de shape sin tocar páginas.
