# Data

Schema completo: PostgreSQL (metadata), Pinecone (vectores), Redis (cache + estado), Obsidian (notas).

---

## 1 · PostgreSQL

Versión: **Postgres 16-alpine**. Driver: **asyncpg 0.30**. ORM: **SQLAlchemy 2.0** async style. Migrations: **Alembic 1.15**.

Definición en `backend/app/models/schemas.py`. Migración inicial en `backend/alembic/versions/001_initial_schema.py`.

### 1.1 Diagrama lógico

```
                    ┌────────────────┐
                    │  repos         │ ◄────┐
                    │  (catálogo)    │      │
                    └───────┬────────┘      │
                            │ 1:1            │ N:M
                            ▼                │
                    ┌────────────────┐      │
                    │ repo_profiles  │      │
                    │ (IA-generated) │      │
                    └────────────────┘      │
                                            │
                    ┌────────────────┐      │
                    │ repo_relations │──────┘
                    │ (aristas)      │
                    └────────────────┘

   ┌────────────┐    ┌──────────┐    ┌──────────┐
   │ sync_log   │    │ reports  │    │ project_ │
   │ (auditoría)│    │          │    │ ideas    │
   └────────────┘    └──────────┘    └──────────┘

   ┌──────────────────┐          ┌──────────────────────┐
   │  conversations   │ 1:N ───► │ conversation_messages│
   │  (chat threads)  │          │ (mensajes)           │
   └──────────────────┘          └──────────────────────┘
```

### 1.2 Tablas

#### `repos`

Metadata de cada repositorio starred.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | UUID PK | generado client-side con `uuid.uuid4` |
| `github_id` | int unique | id de la API de GitHub (estable) |
| `full_name` | str unique | `"owner/repo"` |
| `description` | text nullable | description de GitHub |
| `language` | str nullable | lenguaje principal |
| `topics` | text[] | tags de GitHub |
| `stars_count` | int | en el momento del sync |
| `forks_count` | int | |
| `license` | str nullable | SPDX id |
| `pushed_at` | timestamptz | última actividad upstream |
| `created_at` | timestamptz | cuando se creó el repo |
| `starred_at` | timestamptz | cuando lo starreaste |
| `last_synced_at` | timestamptz | última vez procesado por el worker |
| `sync_status` | str | `pending` \| `done` \| `error` |
| `metadata_extra` | JSONB | escape hatch (e.g. `default_branch`) |
| `removed` | bool | soft-delete cuando deja de estar starred |

**Índices**: `starred_at`, `sync_status`, `language`.

#### `repo_profiles`

Perfil generado por LLM, uno por repo.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | UUID PK | |
| `repo_id` | UUID FK→repos unique | one-to-one |
| `summary` | text | 2-3 oraciones |
| `categories` | text[] | de un vocabulario controlado (AI/ML, LLM, etc.) |
| `technologies` | text[] | libraries/frameworks detectados |
| `capabilities` | text[] nullable | qué puede hacer |
| `integration_points` | text[] nullable | APIs/protocolos que expone o consume |
| `use_cases` | text[] nullable | aplicaciones prácticas |
| `complexity_level` | str nullable | `beginner` \| `intermediate` \| `advanced` |
| `raw_content` | text | README + key files concatenados (para regenerar embeddings) |
| `generated_at` | timestamptz | |
| `model_used` | str | e.g. `"claude-haiku-4-5"` |

ON DELETE CASCADE desde `repos`.

#### `repo_relations`

Aristas del grafo. Direccionales conceptualmente pero un par (a,b) solo aparece una vez.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | UUID PK | |
| `repo_a_id` | UUID FK→repos | |
| `repo_b_id` | UUID FK→repos | |
| `relation_type` | str | `complementary` \| `alternative` \| `builds_on` \| `integrates_with` |
| `strength` | float | 0.0–1.0 |
| `reasoning` | text nullable | explicación del LLM |
| `discovered_at` | timestamptz | |

**Constraint**: `unique(repo_a_id, repo_b_id)` previene duplicados.
**Índices**: `repo_a_id`, `repo_b_id`, `strength`.

ON DELETE CASCADE en ambos FKs — si borras un repo, todas sus aristas se van.

#### `project_ideas`

Ideas generadas por `/api/chat/suggest`.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | UUID PK | |
| `title` | text | |
| `description` | text | 2-3 oraciones |
| `repo_ids` | UUID[] | los repos que la idea combina |
| `category` | str nullable | |
| `feasibility_score` | float nullable | 0–1 |
| `innovation_score` | float nullable | 0–1 |
| `detailed_plan` | text nullable | 3-5 bullets |
| `created_at` | timestamptz | |
| `user_rating` | int nullable | reservado para futuro feedback de usuario |

#### `reports`

Publicaciones generadas por `/api/reports/generate`.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | UUID PK | |
| `title` | text | extraído del markdown si tiene H1, sino auto |
| `report_type` | str | `full_landscape` \| `project_ideas` \| `tech_stack_combos` \| `gap_analysis` |
| `content` | text | markdown completo |
| `filters` | JSONB nullable | filtros usados al generar |
| `created_at` | timestamptz | |

**Índice**: `created_at` desc para listado.

#### `sync_log`

Auditoría de cada sync.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | UUID PK | |
| `started_at` | timestamptz | |
| `finished_at` | timestamptz nullable | |
| `repos_added` | int | |
| `repos_updated` | int | |
| `repos_removed` | int | |
| `status` | str | `running` \| `completed` \| `failed` \| `cancelled` |
| `error_message` | text nullable | excerpt del exception |

**Índice**: `started_at` desc.

#### `conversations`

Threads de chat persistidos en Postgres (antes solo vivían en Redis y se perdían con un flush). Source-of-truth; Redis solo cachea el histórico activo.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | UUID PK | mismo UUID que se devuelve en SSE como `conversation_id` |
| `title` | text nullable | derivado del primer mensaje (auto) o seteado por el usuario |
| `created_at` | timestamptz | |
| `updated_at` | timestamptz | bumpeado en cada nuevo mensaje; usado para ordenar el listado |

**Índice**: `updated_at` desc.

#### `conversation_messages`

Mensajes individuales de cada thread.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | UUID PK | |
| `conversation_id` | UUID FK→conversations | ON DELETE CASCADE |
| `role` | str | `user` \| `assistant` |
| `content` | text | mensaje completo (sin truncar) |
| `created_at` | timestamptz | orden estable dentro del thread |

**Índices**: `conversation_id`, `(conversation_id, created_at)` para reproducir orden.

El endpoint `GET /api/chat/conversations?search=...` hace ILIKE en `conversations.title` **y** `conversation_messages.content` (matchea cualquier mensaje del thread). La paginación usa `limit`/`offset` sobre conversations.

### 1.3 Migraciones Alembic

Configurado en `backend/alembic/`:

- `env.py` — async engine config. Apunta a `Base.metadata` de `schemas.py`
- `versions/001_initial_schema.py` — crea las 6 tablas originales + índices + constraints
- `versions/002_add_conversations.py` — agrega `conversations` + `conversation_messages` con FK + cascade + índices. El `entrypoint.sh` corre `alembic upgrade head` así que aplica automáticamente al redeploy.

Comandos:
```bash
alembic upgrade head                          # aplicar todas las pendientes
alembic revision --autogenerate -m "msg"      # generar nueva desde diff de modelos
alembic downgrade -1                          # revertir una
alembic history                                # ver historial
```

> **Convención**: las migraciones generadas por `--autogenerate` SIEMPRE deben revisarse a mano antes de commitear. Alembic puede inferir mal cambios con default values o tipos específicos de Postgres.

---

## 2 · Pinecone

Index único: **`stargraph`** (configurable via `PINECONE_INDEX_NAME`).
Dimensión: **3072** (text-embedding-3-large).
Métrica: **cosine**.
**Debes crearlo manualmente** en el dashboard de Pinecone antes de la primera ingestión.

### 2.1 Namespaces

Tres namespaces principales + uno opcional. Cada repo upsertea **3 vectores** (uno por namespace) con id `{repo_id}-{namespace}`.

| Namespace | Texto que se embebe | Para qué |
|---|---|---|
| `identity` | summary + categories + technologies | "qué es X" — default en chat |
| `content` | raw README + key files (truncado a 8000 chars) | "cómo funciona X" |
| `integration` | capabilities + integration points + use cases | "qué se conecta con X" — usado por relation_builder |
| `obsidian` | tu propias notas en `<vault>/Stargraph/Notes/*.md` | RAG sobre annotations |

### 2.2 Metadata por vector

Cada upsert incluye:

```json
{
  "repo_id": "uuid",
  "full_name": "owner/repo",
  "language": "Python",
  "categories": ["AI/ML"],
  "technologies": ["FastAPI", "..."],
  "stars_count": 1234,
  "complexity_level": "intermediate"
}
```

Esto permite filtrar en la query: `filter={"language": {"$eq": "Python"}}`.

Para namespace `obsidian` la metadata es distinta:
```json
{
  "source": "obsidian",
  "path": "Stargraph/Notes/my-thoughts.md",
  "title": "my-thoughts"
}
```

### 2.3 Lifecycle de vectores

| Evento | Acción |
|---|---|
| Repo nuevo procesado | upsert × 3 namespaces |
| Repo re-procesado | `delete_by_repo(repo_id)` × 3 namespaces, luego upsert × 3 |
| Repo borrado | (manualmente o por desestrellar — no auto) |
| Nota Obsidian agregada | upsert en namespace `obsidian` con `note_vector_id(path)` |

### 2.4 Costos

Embeddings (text-embedding-3-large, $0.13/M tokens):
- ~8000 chars × 3 embeddings × 1973 repos ≈ 12M tokens ≈ **$1.50** primera ingestión
- Re-ingestión incremental despreciable

Pinecone Starter (free tier):
- 1 index, 100k vectores, suficiente para Stargraph (~6k vectores en 3 namespaces)

---

## 3 · Redis

Versión: **redis 7-alpine**. Driver: **redis 5.3 async**. Sin persistencia configurada (volátil pero respaldado por volume `redisdata`).

### 3.1 Keys

| Pattern | Tipo | TTL | Set por |
|---|---|---|---|
| `sync:status` | JSON | 1h | `_report()` del worker |
| `sync:cancel` | string `"1"` | sin TTL (se borra al consumir) | `POST /api/sync/cancel` — flag que el worker chequea entre repos |
| `chat:{conversation_id}` | JSON array | 24h | `ChatService.chat` después de cada turno; **cache solamente** — Postgres es source-of-truth |
| `health:external` | JSON | 60s | `SyncService._external_health` |

### 3.2 Layout JSON

#### `sync:status` durante un sync

```json
{
  "status": "processing",
  "processed": 847,
  "total": 1973,
  "current_repo": "anthropics/anthropic-sdk-python",
  "repos_added": 12,
  "repos_updated": 3
}
```

#### `chat:abc-123`

```json
[
  { "role": "user", "content": "..." },
  { "role": "assistant", "content": "..." },
  ...
]
```

Cap a `MAX_CHAT_TURNS * 2 = 40` entries.

#### `health:external`

```json
{
  "pinecone": "ok",
  "github": "ok",
  "github_rate_remaining": 4892,
  "anthropic": "ok",
  "openai": "ok",
  "_checked_at": 1718294400.123
}
```

### 3.3 Operaciones

- **List conversation ids**: `SCAN MATCH chat:*` (NO `KEYS`, que bloquea)
- **Delete conversation**: `DEL chat:{id}`
- **Atomic appends**: read-modify-write (no es atómico real, pero el riesgo de race es bajo: solo un usuario por conversación)

---

## 4 · Obsidian vault

No es realmente una "base de datos", pero es un store persistente con su propio schema. Layout escrito por el backend:

```
<vault root>/<OBSIDIAN_ROOT_FOLDER>/        # default "Stargraph"
├── Repos/
│   ├── anthropics__anthropic-sdk.md
│   ├── openai__openai-python.md
│   └── ...
├── Reports/
│   ├── 2026-06-13 Full Landscape.md
│   └── ...
└── Notes/                                    # creadas por el usuario, leídas para RAG
    ├── my-architecture-thoughts.md
    └── ...
```

### 4.1 Frontmatter de notas auto-generadas

Cada nota de `Repos/` tiene:

```yaml
---
stargraph_id: "uuid"               # marca de auto-generado
github: "owner/repo"
url: "https://github.com/owner/repo"
stars: 1234
forks: 56
language: "Python"
license: "MIT"
category: "AI/ML"
categories: [AI/ML, LLM]
technologies: [FastAPI, Anthropic]
complexity: "intermediate"
starred: "2025-08-12T..."
pushed: "2026-06-01T..."
tags: [stargraph, repo]
---
```

El campo `stargraph_id` es la convención que usamos para distinguir auto-gen vs user-created en `sync_user_notes`.

### 4.2 Body

- H1 con el `full_name`
- Blockquote con el summary
- Sección "Capabilities" / "Integration points" / "Use cases" como listas
- Sección **"Related repositories"** con wikilinks `[[owner__other|owner/other]]`
- Sección "Topics" con hashtags Obsidian
- **`## Notes`** vacía al final — donde tú escribes tus anotaciones. `pull_annotations` lee de aquí.

---

## 5 · Lifecycle completo de un repo

```
Star un repo en GitHub
        │
        ▼
POST /api/sync/trigger  (o cron)
        │
        ▼
GitHubFetcher upsertea en `repos` con sync_status='pending'
        │
        ▼
ContentExtractor + LLMClient → INSERT en `repo_profiles`
        │
        ▼
EmbeddingGenerator → upsert × 3 namespaces en Pinecone
        │
        ▼
sync_status='done', last_synced_at=now
        │
        ▼
RelationBuilder → INSERT en `repo_relations` (uno o más vecinos)
        │
        ▼
[opcional] /api/obsidian/export-repo → escribe Stargraph/Repos/owner__name.md
        │
        ▼
Usuario edita la nota en Obsidian, agrega anotaciones bajo ## Notes
        │
        ▼
[opcional] /api/obsidian/sync-notes → embebe nota a namespace 'obsidian'
        │
        ▼
Chat puede ahora citarla en respuestas
```

---

## 6 · Backup y recuperación

### Postgres

```bash
# Backup
docker compose exec postgres pg_dump -U stargraph stargraph > backup.sql

# Restore
docker compose exec -T postgres psql -U stargraph stargraph < backup.sql
```

### Pinecone

No hay backup automático del free tier. Si pierdes el index:
1. Recréalo en el dashboard de Pinecone con misma config (3072 dims, cosine)
2. Marca todos los repos como `pending`: `UPDATE repos SET sync_status='pending';`
3. Corre `python -m app.worker.cli` — re-embeddea todo (~$1.50)

Los Postgres profiles + raw_content permiten regenerar embeddings sin re-pegar GitHub.

### Redis

Es cache; perderlo solo borra historial de chats y el current sync status. No hay que respaldarlo.

### Obsidian vault

Tu propia responsabilidad. Git, iCloud o Obsidian Sync. Stargraph nunca toca nada fuera de `<root>/Repos/` y `<root>/Reports/`.

---

## 7 · Limpieza y mantenimiento

### Re-procesar perfiles (e.g. tras cambiar el prompt de Claude)

```sql
-- Marca todos como pending pero NO borra los profiles existentes
UPDATE repos SET sync_status = 'pending';
```

Luego `python -m app.worker.cli` reusa los Repos (no re-fetchea de GitHub) pero re-genera profile + embeddings.

### Borrar repos desestrellados

GitHub no notifica "desestrellaste X". El sync incremental solo agrega nuevos. Para limpiar, usa el flag `--reconcile` (CLI) o el query param `?reconcile_removed=true` en el trigger:

```bash
python -m app.worker.cli --reconcile
# o
curl -X POST "http://localhost:8000/api/sync/trigger?incremental=true&reconcile_removed=true"
```

Internamente, `IngestionOrchestrator._reconcile_removed()` compara el set de starred actuales contra la DB y marca `removed=True` los faltantes. Los GraphService y ReposService ya filtran por `removed=False`, así que desaparecen del catálogo sin perder histórico.
