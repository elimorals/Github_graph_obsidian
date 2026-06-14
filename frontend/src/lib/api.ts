// API client for the StarGraph backend.
//
// Base URL strategy:
// - In dev/prod, the browser uses relative `/api/*` paths. Next.js' rewrites
//   (next.config.ts) proxy these to the FastAPI backend at localhost:8000.
// - For SSR or other contexts, set NEXT_PUBLIC_API_URL to override.
// - All adapter logic (snake_case → ui shapes, backend list-of-edges →
//   neighbor list) lives in this file so pages stay UI-focused.

import type {
  AppStats,
  HealthStatus,
  SyncStatus,
  GraphData,
  GraphFilters,
  ClusterData,
  RepoNode,
  NeighborResult,
  NeighborItem,
  Report,
  ReportDetail,
  ReportType,
  RepoListResponse,
  RepoDetail,
  ReposListFilters,
  ObsidianHealth,
  ObsidianExportResult,
  ObsidianBulkResult,
  ObsidianSyncResult,
  ConversationSummary,
  ConversationListResponse,
  ConversationDetail,
} from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

// ---------- Low-level helpers ----------

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`HTTP ${res.status} ${path}: ${text.slice(0, 200)}`);
  }
  return (await res.json()) as T;
}

// ---------- SSE parser (POST-friendly, manual stream reader) ----------

interface ParsedSSE {
  event: string;
  data: string;
}

function parseSSEEvent(raw: string): ParsedSSE | null {
  let eventType = "message";
  const dataLines: string[] = [];
  for (const line of raw.split("\n")) {
    if (line.startsWith(":")) continue; // comment / keep-alive
    if (line.startsWith("event:")) {
      eventType = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).replace(/^\s/, ""));
    }
  }
  if (dataLines.length === 0) return null;
  return { event: eventType, data: dataLines.join("\n") };
}

async function* readSSE(response: Response): AsyncGenerator<ParsedSSE> {
  if (!response.body) throw new Error("Response body is empty (no stream).");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      // SSE events are separated by a blank line: \n\n or \r\n\r\n
      let idx: number;
      while (
        (idx = buffer.indexOf("\n\n")) !== -1 ||
        (idx = buffer.indexOf("\r\n\r\n")) !== -1
      ) {
        const isCRLF = buffer.slice(idx, idx + 4) === "\r\n\r\n";
        const rawEvent = buffer.slice(0, idx);
        buffer = buffer.slice(idx + (isCRLF ? 4 : 2));
        const parsed = parseSSEEvent(rawEvent);
        if (parsed) yield parsed;
      }
    }
    if (buffer.trim()) {
      const parsed = parseSSEEvent(buffer);
      if (parsed) yield parsed;
    }
  } finally {
    reader.releaseLock();
  }
}

type StreamCallbacks = {
  onChunk: (chunk: string) => void;
  onFinish: (finalId: string) => void;
  onError: (error: Error) => void;
};

interface StreamHandle {
  startStream: (
    onChunk: StreamCallbacks["onChunk"],
    onFinish: StreamCallbacks["onFinish"],
    onError: StreamCallbacks["onError"],
  ) => void;
}

function streamEndpoint(
  path: string,
  body: unknown,
  idField: "conversation_id" | "report_id",
): StreamHandle {
  return {
    startStream: (onChunk, onFinish, onError) => {
      void (async () => {
        try {
          const res = await fetch(`${API_BASE}${path}`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              Accept: "text/event-stream",
            },
            body: JSON.stringify(body),
          });
          if (!res.ok) {
            const txt = await res.text().catch(() => "");
            throw new Error(`HTTP ${res.status}: ${txt.slice(0, 200)}`);
          }
          let lastId = "";
          for await (const evt of readSSE(res)) {
            if (evt.event !== "message") continue;
            try {
              const payload = JSON.parse(evt.data);
              if (typeof payload.text === "string") onChunk(payload.text);
              const id = payload[idField];
              if (typeof id === "string" && id) lastId = id;
            } catch {
              // ignore malformed payload
            }
          }
          onFinish(lastId);
        } catch (err) {
          onError(err instanceof Error ? err : new Error(String(err)));
        }
      })();
    },
  };
}

// ---------- Adapters (backend shape → UI shape) ----------

interface RawNode {
  id: string;
  full_name?: string;
  label?: string;
  language?: string | null;
  stars?: number;
  stars_count?: number;
  description?: string;
  summary?: string | null;
  categories?: string[];
  category?: string;
  technologies?: string[];
  complexity?: string | null;
  is_root?: boolean;
}

function adaptRepoNode(raw: RawNode): RepoNode {
  const categories = raw.categories ?? (raw.category ? [raw.category] : []);
  return {
    id: raw.id,
    full_name: raw.full_name || raw.label || "",
    category: categories[0] ?? raw.category,
    categories,
    technologies: raw.technologies ?? [],
    language: raw.language ?? null,
    stars: raw.stars ?? raw.stars_count ?? 0,
    description: raw.description ?? raw.summary ?? undefined,
    summary: raw.summary ?? null,
    complexity: raw.complexity ?? null,
    is_root: raw.is_root,
  };
}

function adaptGraphData(raw: { nodes?: RawNode[]; edges?: GraphData["edges"] }): GraphData {
  return {
    nodes: (raw.nodes ?? []).map(adaptRepoNode),
    edges: raw.edges ?? [],
  };
}

function adaptNeighbors(
  raw: { nodes?: RawNode[]; edges?: GraphData["edges"] },
  rootRepoId: string,
): NeighborResult {
  const nodesById = new Map<string, RepoNode>();
  for (const n of raw.nodes ?? []) {
    const node = adaptRepoNode(n);
    nodesById.set(node.id, node);
  }
  const neighbors: NeighborItem[] = [];
  const seen = new Set<string>();
  for (const e of raw.edges ?? []) {
    const otherId =
      e.source === rootRepoId
        ? e.target
        : e.target === rootRepoId
          ? e.source
          : null;
    if (!otherId || seen.has(otherId)) continue;
    seen.add(otherId);
    const repo = nodesById.get(otherId);
    if (!repo) continue;
    neighbors.push({
      repo,
      relation: {
        type: e.type,
        strength: e.strength,
        reasoning: e.reasoning,
      },
    });
  }
  return { neighbors };
}

// ---------- Public API ----------

export function streamChat(
  message: string,
  conversationId?: string,
  useRerank: boolean = true,
): StreamHandle {
  return streamEndpoint(
    "/api/chat",
    {
      message,
      conversation_id: conversationId ?? null,
      use_rerank: useRerank,
    },
    "conversation_id",
  );
}

export async function queryRepos(
  query: string,
  topK = 20,
  namespace?: string,
  filters?: Record<string, unknown>,
): Promise<{ results: RepoNode[] }> {
  const raw = await request<{ results: RawNode[] }>("/api/chat/query", {
    method: "POST",
    body: JSON.stringify({
      query,
      top_k: topK,
      namespace: namespace ?? null,
      filters: filters ?? null,
    }),
  });
  return { results: (raw.results ?? []).map(adaptRepoNode) };
}

export async function listConversations(
  params: { search?: string; limit?: number; offset?: number } = {},
): Promise<ConversationListResponse> {
  const qs = new URLSearchParams();
  if (params.search) qs.set("search", params.search);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const suffix = qs.toString();
  return request<ConversationListResponse>(
    `/api/chat/conversations${suffix ? `?${suffix}` : ""}`,
  );
}

export async function getConversation(
  id: string,
): Promise<ConversationDetail> {
  return request<ConversationDetail>(`/api/chat/conversations/${id}`);
}

export async function deleteConversation(id: string): Promise<void> {
  await request(`/api/chat/conversations/${id}`, { method: "DELETE" });
}

export async function suggestIdeas(
  repoIds: string[],
  goal?: string,
): Promise<{ ideas: Array<Record<string, unknown>> }> {
  return request("/api/chat/suggest", {
    method: "POST",
    body: JSON.stringify({ repo_ids: repoIds, goal: goal ?? null }),
  });
}

export async function getGraph(filters: GraphFilters): Promise<GraphData> {
  const params = new URLSearchParams();
  if (filters.category) params.set("category", filters.category);
  if (filters.language) params.set("language", filters.language);
  if (filters.min_strength !== undefined)
    params.set("min_strength", String(filters.min_strength));
  if (filters.limit !== undefined) params.set("limit", String(filters.limit));
  const qs = params.toString();
  const raw = await request<{ nodes: RawNode[]; edges: GraphData["edges"] }>(
    `/api/graph${qs ? `?${qs}` : ""}`,
  );
  return adaptGraphData(raw);
}

export async function getClusters(): Promise<ClusterData> {
  return request<ClusterData>("/api/graph/clusters");
}

export async function getNeighbors(
  repoId: string,
  depth = 1,
  minStrength = 0.3,
): Promise<NeighborResult> {
  const params = new URLSearchParams({
    depth: String(depth),
    min_strength: String(minStrength),
  });
  const raw = await request<{ nodes: RawNode[]; edges: GraphData["edges"] }>(
    `/api/graph/repo/${repoId}/neighbors?${params.toString()}`,
  );
  return adaptNeighbors(raw, repoId);
}

export async function getStats(): Promise<AppStats> {
  return request<AppStats>("/api/sync/stats");
}

export async function getHealth(): Promise<HealthStatus> {
  return request<HealthStatus>("/api/sync/health");
}

export async function getSyncStatus(): Promise<SyncStatus> {
  return request<SyncStatus>("/api/sync/status");
}

export async function triggerSync(
  incremental = true,
): Promise<{ status: string; incremental?: boolean }> {
  return request(`/api/sync/trigger?incremental=${incremental}`, {
    method: "POST",
  });
}

export async function listReports(): Promise<Report[]> {
  return request<Report[]>("/api/reports");
}

export function streamReport(
  type: ReportType,
  focusAreas?: string[],
  filters?: Record<string, unknown>,
): StreamHandle {
  return streamEndpoint(
    "/api/reports/generate",
    {
      type,
      filters: filters ?? null,
      focus_areas: focusAreas ?? null,
    },
    "report_id",
  );
}

export async function getReport(id: string): Promise<ReportDetail> {
  return request<ReportDetail>(`/api/reports/${id}`);
}

export async function exportReport(
  id: string,
  format: "md" | "html",
): Promise<Blob> {
  const res = await fetch(`${API_BASE}/api/reports/${id}/export?format=${format}`);
  if (!res.ok) {
    throw new Error(`Export failed: HTTP ${res.status}`);
  }
  return await res.blob();
}

// ---------- Repos catalogue ----------

export async function listRepos(
  filters: ReposListFilters = {},
): Promise<RepoListResponse> {
  const params = new URLSearchParams();
  if (filters.search) params.set("search", filters.search);
  if (filters.category) params.set("category", filters.category);
  if (filters.language) params.set("language", filters.language);
  if (filters.sync_status) params.set("sync_status", filters.sync_status);
  if (filters.sort) params.set("sort", filters.sort);
  if (filters.order) params.set("order", filters.order);
  if (filters.limit !== undefined) params.set("limit", String(filters.limit));
  if (filters.offset !== undefined) params.set("offset", String(filters.offset));
  const qs = params.toString();
  return request<RepoListResponse>(`/api/repos${qs ? `?${qs}` : ""}`);
}

export async function getRepoDetail(id: string): Promise<RepoDetail> {
  return request<RepoDetail>(`/api/repos/${id}`);
}

export async function reprocessRepo(
  id: string,
): Promise<{ status: string; id: string }> {
  return request(`/api/repos/${id}/reprocess`, { method: "POST" });
}

export async function exportCatalogue(
  format: "csv" | "json",
  filters: Pick<ReposListFilters, "search" | "category" | "language"> = {},
): Promise<Blob> {
  const qs = new URLSearchParams();
  qs.set("format", format);
  if (filters.search) qs.set("search", filters.search);
  if (filters.category) qs.set("category", filters.category);
  if (filters.language) qs.set("language", filters.language);
  const res = await fetch(`${API_BASE}/api/repos/export?${qs.toString()}`);
  if (!res.ok) throw new Error(`Export failed: HTTP ${res.status}`);
  return await res.blob();
}

export async function cancelSync(): Promise<{ status: string }> {
  return request("/api/sync/cancel", { method: "POST" });
}

// ---------- Obsidian ----------

export async function getObsidianHealth(): Promise<ObsidianHealth> {
  return request<ObsidianHealth>("/api/obsidian/health");
}

export async function exportRepoToObsidian(
  repoId: string,
): Promise<ObsidianExportResult> {
  return request<ObsidianExportResult>(`/api/obsidian/export-repo/${repoId}`, {
    method: "POST",
  });
}

export async function exportAllReposToObsidian(
  limit?: number,
): Promise<ObsidianBulkResult> {
  const qs = limit ? `?limit=${limit}` : "";
  return request<ObsidianBulkResult>(`/api/obsidian/export-all-repos${qs}`, {
    method: "POST",
  });
}

export async function exportReportToObsidian(
  reportId: string,
): Promise<ObsidianExportResult> {
  return request<ObsidianExportResult>(
    `/api/obsidian/export-report/${reportId}`,
    { method: "POST" },
  );
}

export async function syncObsidianNotes(): Promise<ObsidianSyncResult> {
  return request<ObsidianSyncResult>("/api/obsidian/sync-notes", {
    method: "POST",
  });
}
