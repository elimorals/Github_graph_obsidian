import { create } from "zustand";
import type {
  RepoNode,
  GraphEdge,
  GraphData,
  GraphFilters,
  ClusterData,
} from "@/types";

interface GraphState {
  nodes: RepoNode[];
  edges: GraphEdge[];
  filters: GraphFilters;
  clusters: ClusterData | null;
  selectedNode: RepoNode | null;
  isLoading: boolean;
  setGraphData: (data: GraphData) => void;
  setClusters: (c: ClusterData) => void;
  setLoading: (v: boolean) => void;
  selectNode: (n: RepoNode | null) => void;
  setFilters: (partial: Partial<GraphFilters>) => void;
}

// Conservative default — 300 nodes layout in cose-bilkent within ~2-3s.
// The user can raise this from the controls.
const DEFAULT_FILTERS: GraphFilters = {
  min_strength: 0.5,
  limit: 300,
};

export const useGraphStore = create<GraphState>((set) => ({
  nodes: [],
  edges: [],
  filters: DEFAULT_FILTERS,
  clusters: null,
  selectedNode: null,
  isLoading: false,

  setGraphData: (data) => set({ nodes: data.nodes, edges: data.edges }),
  setClusters: (c) => set({ clusters: c }),
  setLoading: (v) => set({ isLoading: v }),
  selectNode: (n) => set({ selectedNode: n }),
  setFilters: (partial) =>
    set((s) => ({ filters: { ...s.filters, ...partial } })),
}));
