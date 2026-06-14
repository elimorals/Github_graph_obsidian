# Stargraph · Documentation

Índice navegable de toda la documentación del proyecto.

> Stargraph es un sistema personal de grafo de conocimiento sobre repos starred de GitHub: chat conversacional con RAG, visualización del grafo, generación de reportes, e integración bidireccional con Obsidian.

---

## 📚 Documentos

### Para entender el proyecto

| Documento | Cuándo leerlo |
|---|---|
| **[ARCHITECTURE.md](ARCHITECTURE.md)** | Primero. Vista general del sistema, componentes, data flow, decisiones técnicas clave. |
| **[DATA.md](DATA.md)** | Schemas completos: Postgres (6 tablas), Pinecone (4 namespaces), Redis (3 keys), Obsidian vault layout. |

### Para usar el sistema

| Documento | Cuándo leerlo |
|---|---|
| **[DEVELOPMENT.md](DEVELOPMENT.md)** | Setup local, comandos diarios, tests, debugging, problemas comunes. |
| **[API.md](API.md)** | Referencia completa de los ~30 endpoints HTTP con request/response y ejemplos. |

### Para extender el código

| Documento | Cuándo leerlo |
|---|---|
| **[BACKEND.md](BACKEND.md)** | Layout de FastAPI, services, worker pipeline, RAG, resilience, integraciones. |
| **[FRONTEND.md](FRONTEND.md)** | Sistema visual Celestial Cartography, stores Zustand, api.ts adapters, SSE streaming. |

### Para llevarlo a producción

| Documento | Cuándo leerlo |
|---|---|
| **[DEPLOYMENT.md](DEPLOYMENT.md)** | Docker stack, Vercel/Fly.io/Railway, healthchecks, hardening, observabilidad. |
| **[OPERATIONS.md](OPERATIONS.md)** | Setup operativo de integraciones opcionales: Obsidian, Sentry, cron, webhook. |

---

## 🗺️ Por dónde empezar

### "Quiero entender qué hace Stargraph"
→ Lee [`ARCHITECTURE.md`](ARCHITECTURE.md) (10 min)

### "Quiero correr el proyecto localmente"
→ Lee [`DEVELOPMENT.md`](DEVELOPMENT.md), sección 2 (5 min de lectura + 10 min de setup)

### "Quiero conectar mi Obsidian"
→ Lee [`OPERATIONS.md`](OPERATIONS.md), sección 1 (5 min)

### "Quiero modificar el código"
→ Si es backend: [`BACKEND.md`](BACKEND.md) · Si es frontend: [`FRONTEND.md`](FRONTEND.md)

### "Quiero llamar la API desde otra herramienta"
→ Lee [`API.md`](API.md)

### "Quiero desplegarlo en internet"
→ Lee [`DEPLOYMENT.md`](DEPLOYMENT.md), enfócate en sección 7 (Hardening)

---

## 🧱 Stack técnico de un vistazo

```
Backend       Python 3.12 · FastAPI 0.115 · SQLAlchemy 2 async · Alembic
              Anthropic SDK (Haiku/Sonnet/Opus) · OpenAI SDK · Pinecone

Frontend      Next.js 15.1 · React 19 · TypeScript 5 · Tailwind 3
              Zustand 5 · Cytoscape 3 · shadcn/ui (Radix)
              Fraunces + IBM Plex Sans/Serif/Mono (next/font/google)

Storage       Postgres 16 (catalogo + relaciones)
              Pinecone (vectores en 4 namespaces)
              Redis 7 (cache + sync state + chat history)
              Obsidian vault (opcional, bidireccional)

DevOps        Docker Compose (postgres, redis, backend)
              Alembic migrations
              GitHub Actions CI (.github/workflows/ci.yml)
              pytest + vitest
```

---

## 🎨 Vocabulario editorial

Stargraph usa nombres de revista científica en lugar de nombres técnicos. Cuando veas estos términos:

| En docs / UI | En código |
|---|---|
| Observatory | Dashboard (`/`) |
| Discourse | Chat (`/chat`) |
| Constellations | Graph (`/graph`) |
| Library | Repos catálogo (`/repos`) |
| Publications | Reports (`/reports`) |
| Telemetry | Sync (`/sync`) |
| Vault | Obsidian integration (`/obsidian`) |
| Catalogue entry | Repo detail |
| Folio | Page header / numeral |
| Constellation lines | Repo relations |

Es una decisión consciente del sistema visual "Celestial Cartography". Ver [`FRONTEND.md`](FRONTEND.md#2--sistema-visual-celestial-cartography) para el sistema completo.

---

## 🔢 Números relevantes

| Métrica | Valor |
|---|---|
| Repos starred soportados | sin límite teórico; testeado para ~2000 |
| Dimensión de embeddings | 3072 (text-embedding-3-large) |
| Namespaces en Pinecone | 4 (identity / content / integration / obsidian) |
| Endpoints HTTP | ~36 |
| Páginas frontend | 7 |
| Tests | 27 (15 backend, 12 frontend) |
| Tiempo ingestión completa | 4-6 horas para 2000 repos |
| Costo ingestión inicial | $30-55 USD (−~90% input tokens con prompt caching) |
| Costo mensual operacional | $5-20 USD |

---

## 📜 Sobre estos documentos

Escritos en español, contenido técnico con términos en inglés cuando matchea el código (función `streamChat`, archivo `api.ts`).

**Convenciones**:
- Code blocks con lenguaje específico (`python`, `ts`, `bash`, `sql`)
- Paths absolutos relativos al repo (no `~/...`)
- Comandos copy-pasteables sin prompt (`$`, `>`) prefijo
- Tablas para opciones, prosa para razonamiento

**Mantenimiento**: cuando hagas cambios grandes al código, actualiza la doc afectada. Si un endpoint cambia, [`API.md`](API.md); si cambia un schema, [`DATA.md`](DATA.md); si cambia arquitectura, [`ARCHITECTURE.md`](ARCHITECTURE.md).

---

## 📝 Resumen ejecutivo (TL;DR del proyecto)

Stargraph transforma tus repos starred de GitHub de un "bookmark dump" en un atlas navegable:

1. **Ingestión**: worker que paginé `/user/starred`, lee README + key files, usa Claude Haiku para clasificar cada repo (summary, categorías, tecnologías, capabilities), genera 3 embeddings con OpenAI por repo y los indexa en Pinecone.

2. **Relaciones**: para cada repo, busca top-K vecinos en el namespace `integration`, y usa Claude Sonnet para clasificar la relación (`complementary` / `alternative` / `builds_on` / `integrates_with`) con un score 0-1.

3. **Tres superficies de uso**:
   - **Chat RAG** con re-rank Claude — preguntas en lenguaje natural sobre la colección
   - **Grafo visual** con Cytoscape — explorar relaciones
   - **Reportes** generados con Claude Opus — landscape, project ideas, gap analysis

4. **Bidireccional con Obsidian**: exporta cada repo como nota markdown con frontmatter y wikilinks. Tus anotaciones bajo `## Notes` se indexan a Pinecone **automáticamente durante la ingestión** y el chat puede citarlas.

5. **Single-user, local-first**: diseñado para correr en tu máquina. Costo total: $30-55 inicial + $5-20/mes. Prompt caching de Anthropic ahorra ~90% de input tokens en turnos repetidos.

6. **Operación segura**: rate limit por IP (`slowapi`), body size limits Pydantic, conversations persistidas en Postgres (sobreviven flush de Redis), cancel de sync en curso, cleanup de repos desestrellados, re-procesar un repo desde la UI, exports CSV/JSON/SVG.

El proyecto es **production-ready en código** (resiliente, testeado, documentado, dockerizado, CI). Lo único pendiente para usarlo es: API keys + Pinecone index + ingestión inicial.

Ver [`DEVELOPMENT.md`](DEVELOPMENT.md#2--setup-inicial) para arrancar.
