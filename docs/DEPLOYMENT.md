# Deployment

Guía para desplegar Stargraph fuera de tu máquina. Cubre Docker stack completo, opciones de hosting, env vars, healthchecks, hardening y observabilidad.

> Stargraph fue diseñado como **single-user local** primero. Antes de exponerlo público, lee [§ 7 Hardening](#7--hardening).

---

## 1 · Anatomía del deployment

Cuatro procesos:

| Proceso | Stateless? | Notas |
|---|---|---|
| **postgres** | No | Necesita volume persistente |
| **redis** | Sí (en Stargraph es solo cache) | Volume opcional |
| **backend** (uvicorn) | Sí | Multi-instance OK; el worker corre en background_task del mismo proceso |
| **frontend** (next start) | Sí | Multi-instance OK |

El **worker NO es un proceso separado** — corre como `BackgroundTask` dentro del proceso backend cuando llega `POST /api/sync/trigger`. Esto simplifica el deploy (1 imagen vs 2) pero significa que un restart durante un sync largo lo aborta.

Para correr el worker independiente:
```bash
docker compose run --rm backend python -m app.worker.cli --full
```

---

## 2 · Docker Compose (recomendado para empezar)

El `docker-compose.yml` del repo ya levanta los 3 servicios con healthchecks.

```yaml
services:
  postgres:
    image: postgres:16-alpine
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U stargraph -d stargraph"]
      interval: 5s
  redis:
    image: redis:7-alpine
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
  backend:
    build: ./backend
    depends_on:
      postgres: { condition: service_healthy }
      redis: { condition: service_healthy }
    entrypoint: ["/bin/sh", "/app/scripts/entrypoint.sh"]
    restart: unless-stopped
```

### 2.1 `entrypoint.sh` (`backend/scripts/`)

```sh
#!/usr/bin/env sh
set -e
DB_HOST="${POSTGRES_HOST:-postgres}"
DB_PORT="${POSTGRES_PORT:-5432}"

echo "→ Waiting for Postgres at ${DB_HOST}:${DB_PORT}…"
for i in $(seq 1 30); do
    nc -z "$DB_HOST" "$DB_PORT" 2>/dev/null && break
    sleep 1
done

echo "→ Running Alembic migrations…"
alembic upgrade head || echo "  (already at head)"

echo "→ Starting uvicorn"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Espera Postgres, corre migraciones, arranca uvicorn. **Idempotente** — si las migraciones ya están aplicadas, no falla.

### 2.2 Variables de entorno

Crea `stargraph/.env` con todas las keys (el compose lo lee con `env_file: .env`):

```env
GITHUB_TOKEN=...
GITHUB_USERNAME=...
ANTHROPIC_API_KEY=...
OPENAI_API_KEY=...
PINECONE_API_KEY=...
PINECONE_INDEX_NAME=stargraph
LOG_LEVEL=INFO
CORS_ORIGINS=https://stargraph.tudominio.com
```

Las URLs internas (DATABASE_URL, REDIS_URL) ya están hardcodeadas en el compose.

### 2.3 Arrancar

```bash
docker compose up -d                # primer arranque, build incluido
docker compose logs -f backend      # ver logs en vivo
docker compose ps                   # estado de los servicios
```

Healthcheck del backend tarda ~15s después de start. Si el deploy queda en `starting`, revisa logs.

---

## 3 · Frontend deployment

El frontend es Next.js standard. Tres caminos:

### 3.1 Vercel (más simple)

```bash
cd frontend
npx vercel
```

Configura:
- **Root directory**: `frontend`
- **Build command**: `npm run build`
- **Output**: automático (Next.js)
- **Env var**: `NEXT_PUBLIC_API_URL=https://api.stargraph.tudominio.com`

Para que `/api/*` funcione (los `rewrites` de `next.config.ts` solo aplican en dev), debes:
- **Opción A**: cambiar `api.ts` para usar `NEXT_PUBLIC_API_URL` siempre — ya lo hace
- **Opción B**: agregar rewrites en `next.config.ts` que vayan a la URL pública del backend en prod

### 3.2 Docker (si quieres todo en uno)

Crea `frontend/Dockerfile`:

```dockerfile
FROM node:20-alpine AS deps
WORKDIR /app
COPY package*.json ./
RUN npm ci --omit=dev --no-audit --no-fund

FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public
EXPOSE 3000
CMD ["node", "server.js"]
```

Requiere `output: "standalone"` en `next.config.ts`:
```ts
const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() { ... }
};
```

Agrega al `docker-compose.yml`:

```yaml
  frontend:
    build: ./frontend
    ports: ["3000:3000"]
    environment:
      NEXT_PUBLIC_API_URL: http://backend:8000
    depends_on: [backend]
```

### 3.3 Railway / Render / Fly.io

Cualquier plataforma con Docker buildpack funciona. Tres servicios separados:
- Postgres (managed por la plataforma)
- Redis (managed o sidecar)
- Backend (build desde `backend/`)
- Frontend (build desde `frontend/` o Vercel)

---

## 4 · Migración inicial

Cuando despliegas por primera vez, las tablas no existen. Tres formas:

**Por el entrypoint** (ya lo hace en Docker compose):
```sh
alembic upgrade head
```

**Manualmente**:
```bash
docker compose exec backend alembic upgrade head
# o
DATABASE_URL=... alembic upgrade head
```

**En CI/CD antes del deploy**:
```yaml
- name: Migrate
  run: |
    pip install -r backend/requirements.txt
    cd backend && alembic upgrade head
  env:
    DATABASE_URL: ${{ secrets.DATABASE_URL }}
```

---

## 5 · Healthchecks

Stargraph expone `GET /api/sync/health` que devuelve estado de DB + Redis + Pinecone + GitHub + Anthropic + OpenAI.

**Para uptime monitoring** (UptimeRobot, BetterStack, etc):
- URL: `https://api.tudominio.com/api/sync/health`
- Expected status: 200
- Expected body substring: `"status":"ok"`

> El endpoint cachea probes externos 60s, así que polleo de cada 30s no genera tráfico extra hacia los SDKs.

**Healthcheck en Dockerfile** (ya incluido):
```dockerfile
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=4 \
    CMD python -c "import urllib.request, sys; urllib.request.urlopen('http://localhost:8000/api/sync/health', timeout=3); sys.exit(0)"
```

---

## 6 · CI/CD (`.github/workflows/ci.yml`)

Cuatro jobs en paralelo, corriendo en push/PR a `main`:

| Job | Qué hace |
|---|---|
| `backend-tests` | `pytest` con env vars placeholder |
| `frontend-tests` | `npm test` (vitest) |
| `frontend-build` | `npm run build` (catch errores de tipos en producción) |
| `frontend-lint` | `npm run lint` |

Para agregar deploy automático en `main`:

```yaml
  deploy-backend:
    needs: [backend-tests, frontend-build]
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: superfly/flyctl-actions/setup-flyctl@master
      - run: flyctl deploy --remote-only
        working-directory: ./backend
        env:
          FLY_API_TOKEN: ${{ secrets.FLY_API_TOKEN }}
```

Ajusta según tu plataforma. **Nunca interpoles `github.event.*.body` u otros inputs no controlados en `run:` commands** — usa `env:` con quoting (ver el comentario inline en `ci.yml`).

---

## 7 · Hardening

Las decisiones default son seguras para uso local single-user, pero para internet público necesitas:

### 7.1 Autenticación

Stargraph **no tiene auth**. Si lo expones, agrega:

**Opción ligera** — basic auth en proxy reverso (nginx/Caddy):
```nginx
location /api/ {
    auth_basic "Stargraph";
    auth_basic_user_file /etc/nginx/.htpasswd;
    proxy_pass http://backend:8000/api/;
}
```

**Opción robusta** — OAuth GitHub via Auth.js en el frontend + JWT en endpoints sensibles. No implementado por defecto, requiere trabajo.

### 7.2 CORS

Default: `CORS_ORIGINS=http://localhost:3000`. Para prod:
```env
CORS_ORIGINS=https://stargraph.tudominio.com
```
**No** uses `*`. El código nunca lo permite; sería un cambio explícito al `app/main.py`.

### 7.3 Secret management

- `.env` en local
- Secrets manager (Fly secrets, Vercel env vars, AWS Parameter Store) en prod
- **NUNCA** commitear `.env`. `.gitignore` ya lo cubre.

### 7.4 Rate limiting de la API pública

**Ya implementado out-of-the-box** en `app/core/rate_limit_api.py` con `slowapi`, key = IP del cliente. Cada endpoint lleva su decorador `@api_limiter.limit("X/minute")`. Defaults:

| Endpoint | Límite |
|---|---|
| chat | 30/min |
| query | 60/min |
| suggest | 10/min |
| reports/generate | 5/min |
| sync/trigger, sync/cancel | 5/min |
| repos (list) | 120/min |
| default | 200/min |

Body size limits en Pydantic también (chat message 4000, query 1000, suggest goal 500, focus_areas 10×200). Si necesitas ajustar a tu carga real, edita `rate_limit_api.py` y los `Field(max_length=...)` en `app/models/schemas.py`.

### 7.5 TLS

- En Docker local: HTTP es OK
- En prod: termina TLS en un proxy (Caddy, Cloudflare, plataforma managed)
- **NO** deshabilites `verify` en httpx para destinos públicos. El default seguro está en `_should_verify_tls()` (solo loopback se relaja)

### 7.6 Logging seguro

Ya configurado en `configure_logging` para silenciar httpx/anthropic/openai (que imprimen URLs con tokens en DEBUG). En prod confirma `LOG_LEVEL=INFO`.

---

## 8 · Observabilidad

### 8.1 Logs

Stargraph imprime a stdout con formato estructurado:
```
2026-06-13T15:32:00 · INFO    · app.worker.ingestion · Retry 1 for owner/repo: timeout
```

Captura con tu plataforma:
- **Fly.io**: `flyctl logs`
- **Railway**: dashboard
- **Docker host**: `docker compose logs -f`
- **journald** si corres systemd

Para parsing estructurado considera cambiar a JSON:
```python
import json_log_formatter
formatter = json_log_formatter.JSONFormatter()
```

### 8.2 Métricas

No incluido por default. Para Prometheus, agrega `prometheus-fastapi-instrumentator`:
```bash
pip install prometheus-fastapi-instrumentator
```
```python
from prometheus_fastapi_instrumentator import Instrumentator
Instrumentator().instrument(app).expose(app)
```
Expone `/metrics` con request count + latencias.

### 8.3 Tracing

OpenTelemetry funciona con FastAPI. Ver [docs OTel](https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/fastapi/fastapi.html).

### 8.4 Sentry (errores)

**Ya implementado out-of-the-box**. `sentry-sdk[fastapi]==2.18.0` está en `requirements.txt`, y `configure_sentry()` se llama en el lifespan de `app/main.py` con `FastApiIntegration` + `LoggingIntegration` configurados.

Para activarlo en prod, solo poné el DSN en `.env`:

```env
SENTRY_DSN=https://<key>@o123456.ingest.sentry.io/789
```

Si la variable está vacía, `configure_sentry()` es no-op — no hay penalty por dejarla unset en desarrollo.

Frontend: `npx @sentry/wizard@latest -i nextjs` en `frontend/` (esto no está pre-implementado porque depende de la versión de Next y de cómo desplegues).

---

## 9 · Backups

### 9.1 Postgres

```bash
# Backup ad-hoc
docker compose exec postgres pg_dump -U stargraph stargraph | gzip > backup-$(date +%F).sql.gz

# Cron diario (host)
0 3 * * * docker compose -f /path/to/stargraph/docker-compose.yml exec -T postgres pg_dump -U stargraph stargraph | gzip > /backups/stargraph-$(date +\%F).sql.gz
```

Plataformas managed (Supabase, Neon, Fly Postgres) ya hacen backups automáticos.

### 9.2 Pinecone

No tiene backup en free tier. La recuperación es regenerar:
```sql
UPDATE repos SET sync_status = 'pending';
```
Y correr `python -m app.worker.cli` — re-embeddea desde `raw_content` en Postgres sin re-pegar GitHub. ~$1.50.

### 9.3 Redis

Es cache puro. No backups necesarios.

---

## 10 · Scaling

Para single-user con 1973 repos: **no escala**, no lo necesita. Pero si pones varios usuarios:

### Backend horizontal

`uvicorn --workers N` o `gunicorn -w N -k uvicorn.workers.UvicornWorker`. AppState se construye por worker (un set de clients cada uno).

Problema: el lock de sync vía Redis solo previene múltiples syncs *globales*, no por-usuario. Para multi-tenant necesitas:
- Particionar por `user_id` en todos los models
- Lock por usuario en Redis
- Auth real

### Background worker separado

En vez de `BackgroundTask`, usa Celery / RQ / Arq con Redis como broker. El proceso uvicorn solo encola; un worker dedicado consume.

```python
# Pseudo-código con arq
from arq import create_pool
async def trigger_sync(ctx, incremental: bool):
    await IngestionOrchestrator().run_sync(incremental=incremental)
```

Ventajas: restarts del API no abortan ingestiones, log más limpio.

### Pinecone

Free tier sirve hasta ~5k stars. Más allá necesitas el plan paid (~$70/mes para Starter).

---

## 11 · Migraciones zero-downtime

Para upgrades sin tirar la app:

1. Diseña migraciones **aditivas** primero (nueva columna nullable, nueva tabla)
2. Deploy backend con código que escribe a la columna nueva pero todavía lee de la vieja
3. Backfill (script ad-hoc)
4. Deploy backend que lee de la nueva
5. Deploy migration que dropea la vieja columna

Stargraph es pequeño así que el downtime de 30s con `alembic upgrade head` en redeploy es aceptable. No vale la complejidad por defecto.

---

## 12 · Costos esperados en producción

Estimación para un usuario con ~2000 repos starred:

| Concepto | One-time | Mensual |
|---|---|---|
| Ingestión inicial (LLM + embeddings) | $30–55 | — |
| Chat (~100 turns/mes, Haiku rerank + Sonnet response) | — | $1–3 |
| Reports (~5/mes, Opus) | — | $2–5 |
| Pinecone (Free tier) | — | $0 |
| Postgres + Redis (managed Free tier) | — | $0–5 |
| Backend hosting (Fly free tier) | — | $0–5 |
| Frontend hosting (Vercel free) | — | $0 |
| **Total mensual** | $30–55 inicial | **$5–20** |

**Cost-saver activo**: `LLMClient` aplica prompt caching de Anthropic en todo system prompt `>= 4096` chars. En chat conversacional, el segundo turno en adelante ahorra ~90% de input tokens — la diferencia entre $3 y $0.50 al mes en chat intensivo. Stats en `llm.cache_stats()`. Toggle `use_rerank=false` en el body del chat para saltar el rerank Claude y bajar otro escalón cuando la query es muy específica.

---

## 13 · Checklist pre-deploy

- [ ] `.env` con todas las keys reales (no placeholders)
- [ ] `PINECONE_INDEX_NAME` apunta a un index con 3072 dims, cosine
- [ ] `CORS_ORIGINS` apunta a la URL pública del frontend (no `localhost`)
- [ ] `LOG_LEVEL=INFO` (no DEBUG)
- [ ] Alembic migraciones aplicadas
- [ ] Healthcheck `/api/sync/health` devuelve `status: "ok"`
- [ ] Healthcheck endpoint configurado en uptime monitor
- [ ] Backup automático de Postgres configurado
- [ ] Logs capturados y consultables
- [ ] [Opcional] Sentry activado con DSN
- [ ] [Opcional] Rate limit middleware si la API es pública
- [ ] [Opcional] Auth si la API es pública
