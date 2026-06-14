// Domain types shared across pages, components, stores and the API layer.
// These mirror the shapes the backend services return (after the api.ts adapter
// normalizes them) — keep them in sync if the backend response shapes change.

// ---------- Chat ----------

export type ChatRole = "user" | "assistant";

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
}

// ---------- Dashboard / Stats ----------

export interface AppStats {
  total_repos: number;
  categories_count: number;
  relations_count: number;
  ideas_count: number;
  top_languages?: { language: string; count: number }[];
  sync_status_counts?: {
    pending: number;
    done: number;
    error: number;
  };
}

// ---------- Health ----------

export interface HealthStatus {
  status: "ok" | "degraded" | string;
  db: "ok" | "error" | string;
  redis: "ok" | "error" | string;
}

// ---------- Sync ----------

export interface SyncStatus {
  status: string; // 'idle' | 'running' | 'completed' | 'failed' | 'processing'
  total?: number;
  processed?: number;
  repos_added?: number;
  repos_updated?: number;
  repos_removed?: number;
  started_at?: string | null;
  finished_at?: string | null;
  error_message?: string | null;
  latest?: Record<string, unknown> | null;
  current?: Record<string, unknown> | null;
}

// ---------- Graph ----------

export interface RepoNode {
  id: string;
  full_name: string;
  category?: string;
  categories?: string[];
  technologies?: string[];
  language?: string | null;
  stars: number;
  description?: string;
  summary?: string | null;
  complexity?: string | null;
  is_root?: boolean;
}

export interface GraphEdge {
  source: string;
  target: string;
  type: string;
  strength: number;
  reasoning?: string;
}

export interface GraphData {
  nodes: RepoNode[];
  edges: GraphEdge[];
}

export interface GraphFilters {
  category?: string;
  language?: string;
  min_strength: number;
  limit?: number;
}

export interface ClusterEntry {
  category: string;
  size: number;
  repos: { id: string; name: string }[];
}

export interface ClusterData {
  clusters: ClusterEntry[];
}

export interface NeighborRelation {
  type: string;
  strength: number;
  reasoning?: string;
}

export interface NeighborItem {
  repo: RepoNode;
  relation: NeighborRelation;
}

export interface NeighborResult {
  neighbors: NeighborItem[];
}

// ---------- Catalogue ----------

export interface RepoListItem {
  id: string;
  full_name: string;
  description?: string | null;
  language?: string | null;
  stars: number;
  forks: number;
  topics: string[];
  starred_at?: string | null;
  pushed_at?: string | null;
  summary?: string | null;
  categories: string[];
  category?: string | null;
  technologies: string[];
  complexity?: string | null;
  sync_status: string;
}

export interface RepoListResponse {
  items: RepoListItem[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface RepoDetail extends RepoListItem {
  license?: string | null;
  created_at?: string | null;
  last_synced_at?: string | null;
  capabilities: string[];
  integration_points: string[];
  use_cases: string[];
  model_used?: string | null;
  relation_count: number;
}

export interface ReposListFilters {
  search?: string;
  category?: string;
  language?: string;
  sync_status?: "pending" | "done" | "error";
  sort?: "stars" | "name" | "recent" | "starred";
  order?: "asc" | "desc";
  limit?: number;
  offset?: number;
}

// ---------- Conversations ----------

export interface ConversationSummary {
  id: string;
  title?: string | null;
  first_message: string;
  last_role?: string | null;
  last_message_preview: string;
  message_count: number;
  started_at?: string | null;
  last_message_at?: string | null;
}

export interface ConversationListResponse {
  items: ConversationSummary[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface ConversationDetail {
  id: string;
  messages: ChatMessage[];
}

// ---------- Obsidian ----------

export interface ObsidianHealth {
  enabled: boolean;
  transport: "api" | "fs" | "api+fs" | "none";
  root_folder: string;
  ping: {
    status: string;
    transport?: string;
    version?: string;
    http?: number;
    error?: string;
  };
}

export interface ObsidianExportResult {
  status: "ok" | "error" | "disabled" | "not_found";
  path?: string;
  related_count?: number;
}

export interface ObsidianBulkResult {
  status: "ok" | "disabled";
  exported?: number;
  errors?: number;
  total?: number;
}

export interface ObsidianSyncResult {
  status: "ok" | "disabled" | "error";
  indexed?: number;
  skipped?: number;
  found?: number;
  reason?: string;
}

// ---------- Reports ----------

export type ReportType =
  | "full_landscape"
  | "project_ideas"
  | "tech_stack_combos"
  | "gap_analysis";

export interface Report {
  id: string;
  title: string;
  report_type: string;
  created_at: string;
  preview?: string;
}

export interface ReportDetail extends Report {
  content: string;
  filters?: Record<string, unknown> | null;
}
