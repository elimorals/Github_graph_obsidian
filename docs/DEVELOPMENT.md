# Development

Guía para correr Stargraph localmente y desarrollar sobre él. Asume macOS o Linux; Windows con WSL2 funciona igual.

---

## 1 · Requisitos

| Tool | Versión mínima | Por qué |
|---|---|---|
| Python | 3.12 | Required by SQLAlchemy 2 + Pydantic v2 features |
| Node.js | 20 | Next.js 15 requirement |
| npm | 10 | Bundled con Node 20 |
| Docker + Compose | reciente | Postgres + Redis (puedes correrlos nativos si prefieres) |
| Git | cualquiera | |

API keys (todas opcionales en dev — la app arranca sin ellas, las features que las usan fallarán con error claro):

- **GitHub Personal Access Token** con scope `public_repo, read:user` ([crear](https://github.com/settings/tokens))
- **Anthropic API key**
- **OpenAI API key**
- **Pinecone API key** + un index llamado `stargraph` con **3072 dims, métrica cosine**

---

## 2 · Setup inicial

```bash
git clone <url> stargraph
cd stargraph

# 1. Servicios de infraestructura
docker compose up -d postgres redis

# 2. Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. Configurar variables
cp ../.env.example .env
# Edita .env con tus keys

# 4. Aplicar migraciones (incluye 001_initial_schema + 002_add_conversations)
alembic upgrade head

# 5. Arrancar API
uvicorn app.main:app --reload --port 8000
```

En otra terminal:

```bash
cd stargraph/frontend
npm install
npm run dev
```

Abre **http://localhost:3000**. La página `/` carga; si el backend no responde verás errores de proxy `ECONNREFUSED` en la consola del frontend — es esperado hasta que prendas el backend.

---

## 3 · Variables de entorno

### Backend (`backend/.env`)

```env
# GitHub
GITHUB_TOKEN=ghp_...
GITHUB_USERNAME=tu_usuario
GITHUB_STARS_PER_PAGE=100

# Database
DATABASE_URL=postgresql+asyncpg://stargraph:stargraph@localhost:5432/stargraph

# Redis
REDIS_URL=redis://localhost:6379/0

# Pinecone
PINECONE_API_KEY=...
PINECONE_INDEX_NAME=stargraph

# OpenAI (embeddings)
OPENAI_API_KEY=sk-...
EMBEDDING_MODEL=text-embedding-3-large
EMBEDDING_DIMENSIONS=3072

# Anthropic (LLM)
ANTHROPIC_API_KEY=sk-ant-...
LLM_MODEL_FAST=claude-haiku-4-5-20251001
LLM_MODEL_DEFAULT=claude-sonnet-4-6
LLM_MODEL_HEAVY=claude-opus-4-6

# Server
CORS_ORIGINS=http://localhost:3000
LOG_LEVEL=INFO

# Obsidian (opcional)
OBSIDIAN_VAULT_PATH=
OBSIDIAN_API_URL=https://127.0.0.1:27124
OBSIDIAN_API_TOKEN=
OBSIDIAN_ROOT_FOLDER=Stargraph

# Sentry (opcional)
SENTRY_DSN=
```

### Frontend (`frontend/.env.local`, opcional)

Solo necesario si quieres apuntar a un backend remoto:

```env
NEXT_PUBLIC_API_URL=https://backend.example.com
```

Por default Next.js proxea `/api/*` a `http://localhost:8000` vía `next.config.ts`.

---

## 4 · Comandos diarios

### Backend

```bash
# Activar venv
source backend/.venv/bin/activate

# Arrancar con hot reload
cd backend
uvicorn app.main:app --reload --port 8000

# Correr tests
python -m pytest tests/

# Correr un test específico
python -m pytest tests/test_rate_limiter.py -v

# Migración nueva (con DB activa)
alembic revision --autogenerate -m "describe change"

# Aplicar migraciones
alembic upgrade head

# Sync ingestión manual (sample chico recomendado al principio)
python -m app.worker.cli                    # incremental
python -m app.worker.cli --full             # re-procesa todo
python -m app.worker.cli --reconcile        # incremental + marca removed los desestrellados
python -m app.worker.cli --full --reconcile # full + reconcile

# Inspección rápida de DB
docker compose exec postgres psql -U stargraph stargraph
# luego: \dt, SELECT count(*) FROM repos;
```

### Frontend

```bash
cd frontend

npm run dev          # Next dev server con hot reload
npm test             # vitest run
npm run test:watch   # vitest watch
npm run build        # production build
npm run lint         # next lint

# Solo cuando el comando lo necesite
npm install <dep>
npm install -D <dep>
```

### Docker

```bash
docker compose up -d                # postgres + redis + backend
docker compose up -d postgres redis # solo infra, backend nativo
docker compose down                 # bajar todo (mantiene volúmenes)
docker compose down -v              # bajar todo y borrar datos
docker compose logs -f backend      # tail logs
docker compose restart backend      # tras cambios al .env
```

---

## 5 · Tests

### Backend (pytest + pytest-asyncio)

```bash
cd backend
python -m pytest tests/                              # todos
python -m pytest tests/test_rate_limiter.py -v       # uno
python -m pytest -k "json"                           # por nombre
python -m pytest --cov=app --cov-report=term         # con coverage
```

Cobertura intencional:
- `test_rate_limiter.py` — AsyncRateLimiter + with_retry (5 tests)
- `test_rag.py` — format_context + repo_ids (4 tests)
- `test_llm_json_parsing.py` — fence stripping + retry + validation (5 tests con `FakeAnthropic`)
- Heredados: `test_config.py`, `test_models.py` (smoke con sqlite)

**No hay tests de integración** que toquen DB/Pinecone reales — el setup costaría más de lo que aporta. Para esos vale más correr la app y hacer smoke manual.

### Frontend (Vitest)

```bash
cd frontend
npm test                # vitest run
npm run test:watch      # watch mode con UI en terminal
```

Cobertura:
- `src/lib/api.test.ts` — 7 tests con `vi.stubGlobal('fetch', ...)` validando adapters
- `src/lib/stores/chat-store.test.ts` — 5 tests del store

Para testear componentes (no hecho aún) necesitas:
```bash
npm install -D @testing-library/react jsdom
# y cambiar vitest.config.ts → environment: "jsdom"
```

---

## 6 · Debugging

### Backend

**Logs estructurados** en consola (configurado en `app/main.py:configure_logging`):

```
2026-06-13T15:32:00 · INFO    · app.worker.ingestion · Retry 1 for owner/repo: timeout
```

Para más detalle, sube el nivel en `.env`:
```env
LOG_LEVEL=DEBUG
```

Para silenciar libs ruidosas (httpx, anthropic, openai) el código ya las pone en WARNING. Si necesitas ver una de ellas en debug:
```python
logging.getLogger("httpx").setLevel(logging.DEBUG)
```

**Swagger UI**: http://localhost:8000/docs te deja invocar cada endpoint con un form auto-generado.

**ipdb** para breakpoints:
```python
import ipdb; ipdb.set_trace()
```
Funciona dentro de un endpoint async sin más config.

### Frontend

**Console logs** desde error boundaries en `error.tsx`:
```tsx
useEffect(() => {
  console.error("[stargraph] error:", error);
}, [error]);
```

**Network tab** del browser — los SSE streams aparecen ahí en tiempo real, ideales para depurar cuando el chat se traba.

**React DevTools** + **Zustand devtools** — los stores son inspeccionables si las extensiones están instaladas.

**Cytoscape** — el grafo expone `cyRef.current` (interno). Si necesitas debuggear layout, agrega temporalmente:
```ts
(window as any).cy = cyRef.current;
```
Luego en consola: `cy.nodes().length`, `cy.fit()`, etc.

---

## 7 · Hot reload

| Cambio en | Recarga automática |
|---|---|
| `frontend/src/**` | ✅ Next.js Fast Refresh |
| `backend/app/**` | ✅ uvicorn `--reload` |
| `backend/.env` | ❌ Reinicia uvicorn |
| `tailwind.config.ts` | ✅ Next.js detecta |
| `alembic/versions/*.py` | ❌ Necesitas `alembic upgrade head` |
| `docker-compose.yml` | ❌ `docker compose up -d --build` |

---

## 8 · Smoke test sin keys reales

Si no tienes API keys aún, puedes verificar que toda la plomería funciona:

```bash
# 1. Levanta infra y backend
docker compose up -d postgres redis
cd backend && uvicorn app.main:app --reload --port 8000

# 2. Health check
curl http://localhost:8000/api/sync/health
# → {"status": "degraded", "db": "ok", "redis": "ok", "pinecone": "not measured", ...}

# 3. Stats vacíos
curl http://localhost:8000/api/sync/stats
# → {"total_repos": 0, ...}

# 4. Frontend
cd ../frontend && npm run dev
```

El Dashboard mostrará `—` en todas las stats y un error de "Backend unavailable" si falla la conexión. `/graph`, `/repos`, `/chat` mostrarán empty states estilizados.

---

## 9 · Smoke test CON keys (sample chico)

Para no gastar $30-55 USD en la primera prueba, limita la ingestión:

**Opción A** — usa una cuenta de GitHub con pocos stars (puedes crear una de prueba y starrear 10-20 repos)

**Opción B** — patch temporal en `app/worker/github_fetcher.py`:

```python
async def fetch_starred_repos(self, since_starred_at: str | None = None):
    yielded = 0
    page = 1
    while True:
        # ... resto del código ...
        for item in items:
            yield {...}
            yielded += 1
            if yielded >= 10:   # ← temporal
                return
        ...
```

Luego desde `/sync` UI → "Full Re-sync". Verifica:
1. Progress bar avanza con `processed: 7 / 10`
2. Repos aparecen en `/repos`
3. `/graph` muestra los nodos
4. Chat responde citando esos repos

Revierte el patch antes de la ingestión real.

---

## 10 · Problemas comunes

### Backend: `psycopg2` o `asyncpg` falla al instalar

En macOS:
```bash
brew install postgresql@16
```
En Ubuntu:
```bash
sudo apt install libpq-dev
```

### Backend: `alembic upgrade head` falla con "relation already exists"

La DB ya tiene las tablas pero no la fila en `alembic_version`. Marca como aplicada:
```bash
alembic stamp head
```

### Frontend: build error `Module not found: @radix-ui/...`

shadcn copia componentes pero no instala las deps Radix. Si agregas un componente shadcn nuevo, revisa qué `@radix-ui/*` importa y agrégalo:
```bash
npm install @radix-ui/react-<name>
```

Las que ya tenemos: `dropdown-menu`, `progress`, `scroll-area`, `select`, `separator`, `slot`.

### Frontend: `Failed to proxy ECONNREFUSED localhost:8000`

El backend no está corriendo. Arráncalo o detén el frontend.

### Backend: Pinecone `index not found`

Créalo en el dashboard de Pinecone con 3072 dims, cosine. El nombre debe ser el de `PINECONE_INDEX_NAME` (default `stargraph`).

### Worker: queda en `status: error` para muchos repos

Revisa `error_message` en `sync_log` y los logs. Causas comunes:
- Repos privados o eliminados → README/tree devuelven 404 → procesamos con datos parciales
- Rate limit excedido → bajaste `DEFAULT_RATE_PER_MINUTE` demasiado o GitHub te tira
- LLM devuelve JSON inválido 3 veces → README muy raro, considera saltar manualmente

### LLM responses se cortan

`max_tokens` por defecto es 2048 para chat y classify, 4096 para reports. Si necesitas más:
- Edita el `max_tokens=` en el call específico

---

## 11 · IDE setup (opcional pero útil)

### VS Code

`.vscode/settings.json`:
```json
{
  "python.defaultInterpreterPath": "${workspaceFolder}/backend/.venv/bin/python",
  "python.testing.pytestEnabled": true,
  "python.testing.pytestArgs": ["backend/tests"],
  "[python]": { "editor.formatOnSave": true },
  "[typescriptreact]": { "editor.formatOnSave": true }
}
```

Extensiones recomendadas:
- Python (ms-python.python)
- Pylance
- Tailwind CSS IntelliSense
- ESLint
- Error Lens

### Cursor / Claude Code

Funciona out-of-the-box. Las rutas en este repo siguen las convenciones que ambos esperan.

---

## 12 · Workflow propuesto para features nuevas

1. **Issue / nota**: qué quieres lograr
2. **Endpoints nuevos**: si requiere backend, define el shape en [`API.md`](API.md) primero
3. **Tipos compartidos**: agrega a `frontend/src/types.ts`
4. **Backend**: service → router → registrar en `main.py`
5. **Tests del service**: ponlo en `tests/`, mínimo el happy path + 1 edge case
6. **Frontend**: agrega función en `api.ts` → consume en página/componente
7. **Toast** si la operación puede fallar
8. **Error boundary** si la página completa puede fallar
9. **Smoke test manual** end-to-end
10. **Update docs** si cambia algo público

---

## 13 · Comandos atajos (Cmd+K palette)

Una vez con frontend corriendo, **Cmd+K** (Ctrl+K en Linux/Windows) abre un palette con:
- Navegación a las 7 páginas
- Búsqueda live de repos (debounced 200ms)
- Keyboard nav: ↑↓ Enter Esc

Es el equivalente a `Ctrl+P` de VS Code para Stargraph.
