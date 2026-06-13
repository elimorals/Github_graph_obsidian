import { create } from "zustand";
import type { Report } from "@/types";

interface ReportState {
  reports: Report[];
  streamingContent: string;
  isGenerating: boolean;
  generatingReportId: string | null;
  setReports: (r: Report[]) => void;
  startGeneration: () => void;
  appendContent: (chunk: string) => void;
  finishGeneration: (reportId: string) => void;
  clearGeneration: () => void;
}

export const useReportStore = create<ReportState>((set) => ({
  reports: [],
  streamingContent: "",
  isGenerating: false,
  generatingReportId: null,

  setReports: (r) => set({ reports: r }),

  startGeneration: () =>
    set({
      isGenerating: true,
      streamingContent: "",
      generatingReportId: null,
    }),

  appendContent: (chunk) =>
    set((s) => ({ streamingContent: s.streamingContent + chunk })),

  finishGeneration: (reportId) =>
    set({
      isGenerating: false,
      generatingReportId: reportId || null,
    }),

  clearGeneration: () =>
    set({
      streamingContent: "",
      generatingReportId: null,
    }),
}));
