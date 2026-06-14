# Frontend

Guía del frontend Next.js 15 con el sistema visual **Celestial Cartography**.

> **Stack**: Next.js 15.1 (App Router) · React 19 · TypeScript 5 · Tailwind 3.4 · shadcn/ui (radix-ui) · Zustand 5 · Cytoscape 3 · react-markdown 9 · Vitest 4

---

## 1 · Layout del código

```
frontend/
├── src/
│   ├── app/                              # App Router (Next 13+)
│   │   ├── layout.tsx                    # Root layout + fonts + sidebar + palette + toaster
│   │   ├── page.tsx                      # / Observatory (Dashboard)
│   │   ├── error.tsx                     # Global error boundary
│   │   ├── globals.css                   # CSS variables, theme, prose-celestial
│   │   ├── chat/{page,error}.tsx         # /chat Discourse
│   │   ├── graph/{page,error}.tsx        # /graph Constellations
│   │   ├── repos/page.tsx                # /repos Library
│   │   ├── repos/[id]/page.tsx           # /repos/{id} ficha
│   │   ├── reports/{page,error}.tsx      # /reports Publications
│   │   ├── reports/[id]/page.tsx         # /reports/{id}
│   │   ├── sync/{page,error}.tsx         # /sync Telemetry
│   │   └── obsidian/page.tsx             # /obsidian Vault
│   ├── components/
│   │   ├── ui/                           # shadcn primitives (button, select, dropdown, ...)
│   │   ├── shared/
│   │   │   ├── sidebar.tsx               # Mobile-aware drawer + nav
│   │   │   ├── page-header.tsx           # eyebrow + folio + Fraunces title + rule
│   │   │   ├── theme-toggle.tsx          # ☾/☀ persistente en localStorage
│   │   │   ├── command-palette.tsx       # Cmd+K modal con search
│   │   │   └── toaster.tsx               # bottom-right toast queue
│   │   ├── chat/
│   │   │   ├── chat-input.tsx
│   │   │   ├── chat-message.tsx
│   │   │   └── conversation-drawer.tsx   # historial
│   │   ├── graph/
│   │   │   ├── graph-canvas.tsx          # Cytoscape + paleta celestial
│   │   │   ├── graph-controls.tsx
│   │   │   └── node-panel.tsx            # ficha lateral
│   │   └── reports/
│   │       ├── report-generator.tsx      # radio-list de 4 tipos
│   │       ├── report-viewer.tsx         # markdown con prose-celestial
│   │       └── export-button.tsx         # md/html
│   ├── lib/
│   │   ├── api.ts                        # 30+ funciones + SSE parser + adapters
│   │   ├── utils.ts                      # cn()
│   │   ├── graph-export.ts               # exportGraphPNG + exportGraphSVG (cy.svg() o fallback manual)
│   │   └── stores/
│   │       ├── chat-store.ts             # Zustand
│   │       ├── graph-store.ts
│   │       ├── report-store.ts
│   │       └── toast-store.ts
│   └── types.ts                          # Tipos compartidos (Repo, Graph, Chat, ...)
├── tailwind.config.ts                    # font families + tokens + animations
├── next.config.ts                        # rewrites /api → :8000
├── vitest.config.ts
└── package.json
```

---

## 2 · Sistema visual: Celestial Cartography

> Concepto: la colección de repos es un atlas astronómico personal. Cartografía celeste antigua + tipografía editorial moderna.

### 2.1 Fuentes

Cargadas vía `next/font/google` en `layout.tsx`:

| Variable CSS | Fuente | Uso |
|---|---|---|
| `--font-display` | Fraunces (italic axis) | Títulos grandes, stats grandes |
| `--font-sans` | IBM Plex Sans | UI base |
| `--font-serif` | IBM Plex Serif | Body, prose, descripciones |
| `--font-mono` | IBM Plex Mono | IDs, eyebrows, metadata, numerals |

**Nunca usar Inter ni Roboto.** Es la apuesta estética anti-AI-slop. Si necesitas otro display, ve a Fraunces; si necesitas otro mono, queda en IBM Plex Mono.

### 2.2 Paleta (CSS variables HSL, en `globals.css`)

**Dark (default)**:
```css
--background: 225 18% 7%      /* deep night */
--foreground: 42 50% 89%      /* paper cream */
--card: 225 19% 11%
--amber: 40 71% 69%           /* sodium-lamp amber (acento primario) */
--celestial: 211 28% 62%      /* azul nocturno (acento secundario) */
--success: 91 36% 64%
--destructive: 5 53% 63%
```

**Light (`.light` class)**:
```css
--background: 42 38% 95%      /* vellum cream */
--foreground: 225 25% 12%     /* deep ink */
--amber: 32 65% 45%           /* burnt amber */
--celestial: 211 38% 38%      /* deep celestial */
```

### 2.3 Clases utility custom

Definidas en `globals.css` bajo `@layer components`:

| Clase | Qué hace |
|---|---|
| `.eyebrow` | uppercase + tracking 0.22em + size 11px — labels de sección |
| `.rule-line` | linear-gradient horizontal sutil — divisores |
| `.tabular` | font-variant-numeric: tabular-nums + lining-nums — stats |
| `.star-dot` | bullet 1×1 animado con keyframe `twinkle` |
| `.prose-celestial` | estilos markdown completos (Fraunces h1, Plex Serif body, amber strong, celestial links, etc.) |

### 2.4 Animaciones

En `tailwind.config.ts`:

```typescript
keyframes: {
  "fade-up":         // entrada con leve translate-y
  twinkle:           // bullet de status
  "ellipsis-pulse":  // dots de "consulting…" en chat
}
```

Uso: `animate-fade-up`, con `[animation-delay:120ms]` para staggered reveals.

### 2.5 Vocabulario editorial

El sidebar y los headers nunca usan los nombres técnicos:

| Técnico | Editorial |
|---|---|
| Dashboard | Observatory |
| Chat | Discourse |
| Graph | Constellations |
| Repos / Catalogue | Library |
| Reports | Publications |
| Sync | Telemetry |
| Obsidian integration | Vault |

Cuando agregues una página nueva, sigue el patrón: nombre con personalidad, no jerga técnica.

### 2.6 PageHeader (componente clave)

Todas las páginas empiezan con:

```tsx
<PageHeader
  eyebrow="Folio § Observatory"  // small caps · pista de sección
  folio="No. 01"                  // numeral · estilo revista
  title="Tonight's Catalogue"     // Fraunces italic 2.6rem
  description="..."               // Plex Serif italic
  actions={<...>}
/>
```

El divisor (`rule-line`) se renderiza automáticamente debajo.

---

## 3 · Arquitectura de páginas

### 3.1 `/` Observatory

Cuatro stats grandes (Fraunces 3.4rem italic + tabular), tres "Excursions" como cards en grid de 1px borders, y un strip de instruments al pie. Sin gradientes, sin íconos genéricos.

### 3.2 `/chat` Discourse

Layout split:
- Mensajes en grid `[auto_1fr]` — la columna izquierda tiene `Q.`/`A.` en Fraunces italic
- Input con border-bottom only (sin box obvio)
- Drawer lateral para historial (slide-in from right) con **input de búsqueda** (filtra por título + contenido de mensajes) y botón **"Load more"** que va trayendo páginas via `?limit=20&offset=N`
- Indicador "consulting…" con 3 dots `animate-ellipsis-pulse`
- Header con **checkbox "Re-rank"** ligado a `useRerank` (default `true`) en `chat-store`. Si lo desactivas, el backend salta el rerank Claude y devuelve top-10 del vector search directo — más rápido y barato, menos preciso. Útil para comparar calidad o cuando la query ya es muy específica.

### 3.3 `/graph` Constellations

Cytoscape full-canvas con:
- Fondo radial-gradient celestial
- Edges curvos (`unbundled-bezier`) con baja opacidad
- Nodos coloreados por categoría (paleta `CATEGORY_COLORS`)
- Labels en mono uppercase
- Corner markers (◯ canvas, X stars · Y edges, scroll·pan·click)
- Switch automático cose-bilkent → cose si nodes > 400
- Banner amber cuando nodes >= limit invitando a filtrar

En el header, **dropdown de export PNG / SVG**. PNG usa `cy.png({full: true, scale: 2})`. SVG llama `exportGraphSVG()` en `lib/graph-export.ts`: si el plugin `cytoscape-svg` está cargado usa `cy.svg()` nativo; sino genera el SVG manualmente recorriendo positions + data del grafo (fallback puro, sin deps adicionales).

### 3.4 `/repos` Library

Buscador con `⌕` glyph y border-bottom only. Filtros como underline-only selects: **All / Pending / Done / Error** para `sync_status`, además de category y language. Listado en `grid-cols-[auto_1fr_auto]` con numerales tabulares, nombres mono, stars en Fraunces. Paginación con `← Previous / Next →`.

En el header de la página, **dropdown "Export ↓"** con dos opciones (CSV / JSON). Respeta los filtros activos: si tienes "AI/ML + Python + Done" seleccionados, el export contiene solo esos repos. Pega a `GET /api/repos/export?format=...&search=...&category=...`.

### 3.5 `/repos/[id]`

Layout 1:2 (sidebar atributos | contenido). Atributos como `<dl>` con border-bottom. Capabilities/integration/use-cases como secciones con glyphs distintos (`✦ ↔ §`). Neighbors al final del sidebar.

En el header de la ficha, botón **"Reprocess ↻"** que pega a `POST /api/repos/{id}/reprocess` — útil cuando cambiaste el prompt de classify o cuando el repo se quedó en `sync_status='error'`. Toast confirmando "Queued for reprocessing"; el nuevo profile aparece en ~30s.

### 3.6 `/reports` Publications + `/reports/[id]`

Generator como **radio-list** (no select, más deliberado). Streaming preview en panel derecho con `prose-celestial`. Lista de past reports con border-bottom y date en mono.

### 3.7 `/sync` Telemetry

Status grande con Fraunces italic. Progress bar visible solo cuando `isRunning`. Instruments con dots de color por estado. 6 pipeline stages como cards de 3-columns en grid de 1px.

Cuando `isRunning`, al lado de los botones de trigger aparece un **botón "Cancel ✕"** que pega a `POST /api/sync/cancel`. El backend marca la flag Redis y el worker sale entre repos — no aborta el repo en proceso a media, por lo que no corrompe nada.

### 3.8 `/obsidian` Vault

Status card con dots de health. Si no está configurado, guía inline paso-a-paso de cómo setupear (con `.env` snippet). Dos acciones: "Export the catalogue" y "Sync your annotations".

---

## 4 · Stores Zustand

### 4.1 `chat-store`

```ts
interface ChatState {
  messages: ChatMessage[];
  conversationId: string | null;
  isStreaming: boolean;
  useRerank: boolean;                // ← default true; checkbox en header
  addUserMessage(content: string): void;
  startAssistantMessage(): string;  // returns id of placeholder
  appendToAssistant(id: string, chunk: string): void;
  setStreaming(v: boolean): void;
  setConversationId(id: string): void;
  setUseRerank(v: boolean): void;
  clearChat(): void;
  loadConversation(id: string, messages: ChatMessage[]): void;
}
```

`useRerank` se persiste al `localStorage` para que la preferencia sobreviva refreshes. Pasa al backend como `use_rerank` en el body de `POST /api/chat`.

El patrón `startAssistantMessage` returns id es importante: deja crear un placeholder vacío y luego `appendToAssistant` solo toca ese id, no el último mensaje (que podría no ser el assistant si el user envió 2 mensajes rápido).

### 4.2 `graph-store`

```ts
nodes, edges, filters, clusters, selectedNode, isLoading
+ setters
DEFAULT_FILTERS = { min_strength: 0.5, limit: 300 }
```

### 4.3 `report-store`

```ts
reports, streamingContent, isGenerating, generatingReportId
+ startGeneration, appendContent, finishGeneration, clearGeneration
```

### 4.4 `toast-store`

```ts
toasts, push(toast), dismiss(id), clear()
toast.success/error/info helpers
```

`push` programa auto-dismiss con `setTimeout(ttl)`. Errors tienen `ttl=8000`, info/success `ttl=5000`.

---

## 5 · `src/lib/api.ts`

Capa de comunicación con el backend. ~30 funciones.

### 5.1 Helpers internos

```ts
async function request<T>(path, init?): Promise<T>  // wrapper sobre fetch con JSON + error
async function* readSSE(response): AsyncGenerator<ParsedSSE>  // parser SSE manual
function streamEndpoint(path, body, idField): StreamHandle  // factory para chat + reports
```

`readSSE` lee `response.body.getReader()`, decodea en UTF-8, separa por `\n\n` (o `\r\n\r\n`), parsea cada evento:

```ts
function parseSSEEvent(raw: string): ParsedSSE | null {
  // event: ...    → eventType
  // data: ...     → dataLines (puede ser multilínea)
  // :comment     → ignora
}
```

### 5.2 Adapters

El backend devuelve shapes ricos; el frontend espera shapes simples. Tres adapters:

```ts
adaptRepoNode(raw)            // categories[] → category singular, full_name fallback
adaptGraphData(raw)           // mapea nodes con adaptRepoNode
adaptNeighbors(raw, rootId)   // {nodes, edges} → {neighbors: [{repo, relation}]}
```

Cuándo hacer adapter vs cambiar backend:
- Cambio trivial (rename, flatten) → backend
- Transformación estructural → adapter

### 5.3 Funciones públicas

Agrupadas por dominio. Ver [`API.md`](API.md) para el contrato HTTP de cada una.

| Categoría | Funciones |
|---|---|
| Chat | `streamChat` (acepta `useRerank`), `queryRepos`, `suggestIdeas`, `listConversations` (acepta `search`, `limit`, `offset`), `getConversation`, `deleteConversation` |
| Graph | `getGraph`, `getClusters`, `getNeighbors` |
| Repos | `listRepos` (acepta `syncStatus`), `getRepoDetail`, `reprocessRepo`, `exportCatalogue` |
| Reports | `listReports`, `streamReport`, `getReport`, `exportReport` |
| Sync | `getStats`, `getHealth`, `getSyncStatus`, `triggerSync` (acepta `reconcileRemoved`), `cancelSync` |
| Obsidian | `getObsidianHealth`, `exportRepoToObsidian`, `exportAllReposToObsidian`, `exportReportToObsidian`, `syncObsidianNotes` |

Las funciones nuevas en detalle:

| Función | Pega a | Notas |
|---|---|---|
| `reprocessRepo(id)` | `POST /api/repos/{id}/reprocess` | Devuelve `{status: "queued"}` |
| `exportCatalogue(format, filters)` | `GET /api/repos/export?format=...` | Descarga blob; `format` `csv` o `json` |
| `cancelSync()` | `POST /api/sync/cancel` | Marca flag Redis; sync sale entre repos |

---

## 6 · Streaming desde el cliente

Patrón usado en `streamChat()` y `streamReport()`:

```tsx
const { startStream } = streamChat(message, conversationId ?? undefined);
startStream(
  (chunk) => appendToAssistant(assistantId, chunk),   // onChunk
  (convId) => {                                        // onFinish
    setConversationId(convId);
    setStreaming(false);
  },
  (error) => {                                         // onError
    appendToAssistant(assistantId, `\n\nError: ${error.message}`);
    setStreaming(false);
  },
);
```

El handle expone `startStream(onChunk, onFinish, onError)`. Bajo el capó:
- POST con `Accept: text/event-stream`
- Itera `readSSE(response)` parseando `data: {"text": "...", "conversation_id": "..."}`
- Llama `onChunk` por cada chunk de texto
- Al terminar, llama `onFinish(lastId)`

---

## 7 · Theme toggle (light/dark)

Patrón anti-flash en 3 pasos:

1. **Inline script** en `<head>` (literal estático, no XSS surface):
   ```ts
   const noFlashScript = `try{
     var t = window.localStorage.getItem('stargraph-theme');
     if (t === 'light') { document.documentElement.classList.add('light'); }
   }catch(e){}`;
   ```
2. **CSS variables** en `globals.css` con override en `.light`
3. **`<ThemeToggle />`** lee/escribe localStorage + toggle de la clase

Sin el script inline tendrías ~200ms de flash dark antes de que React monte.

---

## 8 · Cmd+K command palette

`<CommandPalette />` en root layout. Listener global de keydown que captura `Cmd/Ctrl+K`. Cuando abre:

1. Búsqueda local de las 7 páginas (filtro por `label.includes(query)`)
2. Después de 200ms debounce, llamada a `listRepos({search: query, limit: 6})` para resultados de repos
3. Keyboard nav: ↑↓ + Enter + Esc
4. Body scroll lock mientras está abierto

---

## 9 · Error boundaries

Next.js App Router permite `error.tsx` por ruta. Stargraph tiene 5:

```
src/app/error.tsx              ← global fallback ("Anomaly · The instrument has faltered")
src/app/chat/error.tsx         ← "Discourse interrupted"
src/app/graph/error.tsx        ← "Sky obscured · Could not chart the field"
src/app/reports/error.tsx      ← "Press jammed"
src/app/sync/error.tsx         ← "Telemetry lost"
```

Cada uno muestra el mensaje en Plex Mono dentro de un border destructive, y un botón "Retry" que llama al `reset()` callback de Next.

---

## 10 · Mobile responsive

Sidebar es **drawer en mobile, columna fija en desktop**:

```tsx
<aside className={cn(
  "fixed inset-y-0 left-0 z-50 w-64 transition-transform md:relative md:translate-x-0",
  open ? "translate-x-0" : "-translate-x-full md:translate-x-0",
)}>
```

Hamburger button visible solo en `md:hidden`, fixed top-4 left-4. Backdrop también `md:hidden`. Body scroll lock con `useEffect` cuando drawer abierto.

Layout principal tiene padding responsive: `px-4 pt-16 pb-10 md:px-8 md:pt-10`.

---

## 11 · Tests

```bash
npm test            # vitest run
npm run test:watch  # vitest watch
```

Configurado en `vitest.config.ts` con `environment: "node"` (no necesitamos jsdom) y alias `@/` para `src/`.

Cobertura:
- `src/lib/api.test.ts` — 7 tests con `vi.stubGlobal('fetch', vi.fn())` validando adapters
- `src/lib/stores/chat-store.test.ts` — 5 tests del store

Si necesitas testear un componente, agrega `@testing-library/react` + cambia `environment` a `jsdom`.

---

## 12 · Recetas comunes

### Agregar una nueva ruta

1. Crea `src/app/<name>/page.tsx`
2. Agrega entry en `src/components/shared/sidebar.tsx` con numeral siguiente
3. Agrega `error.tsx` si la ruta hace fetches que pueden fallar
4. Si requiere endpoint nuevo, agrégalo a `api.ts`

### Llamar un nuevo endpoint

1. Agrega tipo en `src/types.ts`
2. Agrega función en `src/lib/api.ts` con `request<T>(...)`
3. Si involucra adapter (singular ↔ array), agrega en `api.ts` antes de retornar
4. Test en `api.test.ts` con `vi.stubGlobal('fetch', ...)`

### Agregar un store

1. Crea `src/lib/stores/<name>-store.ts`
2. Define interface + create con Zustand
3. Si maneja side effects, exporta `helper` similar a `toast.success(...)`
4. Test básico en `<name>-store.test.ts` con `useStore.setState({...})` en beforeEach

### Cambiar fuentes

Edita `src/app/layout.tsx`:
```tsx
import { OtherFont } from "next/font/google";
const display = OtherFont({ subsets: ["latin"], variable: "--font-display", ... });
```
Y actualiza `tailwind.config.ts` si cambias variable names.

---

## 13 · Convenciones

- **Imports**: usa `@/...` paths, no relativos largos
- **Server components by default**: agrega `"use client"` solo cuando uses hooks
- **No emojis en componentes** salvo los glyphs cartográficos (`◯ ✦ ⚹ § ↻ ✧ ◈`)
- **No `console.log` en código mergeado**, sí en `error.tsx` con `useEffect`
- **Toast en cada operación user-visible** que pueda fallar — no dejes errores silenciosos
- **Tabular nums** en cualquier número que cambie (stats, progress, percentages) para evitar saltos visuales
