import { create } from "zustand";

export type ToastKind = "success" | "error" | "info";

export interface Toast {
  id: string;
  kind: ToastKind;
  title: string;
  body?: string;
  ttl?: number; // ms; 0 = sticky
}

interface ToastState {
  toasts: Toast[];
  push: (toast: Omit<Toast, "id">) => string;
  dismiss: (id: string) => void;
  clear: () => void;
}

function genId(): string {
  return Math.random().toString(36).slice(2, 9) + Date.now().toString(36).slice(-4);
}

export const useToastStore = create<ToastState>((set) => ({
  toasts: [],
  push: (toast) => {
    const id = genId();
    const full: Toast = { id, ttl: 5000, ...toast };
    set((s) => ({ toasts: [...s.toasts, full] }));
    if (full.ttl && full.ttl > 0) {
      setTimeout(() => {
        set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }));
      }, full.ttl);
    }
    return id;
  },
  dismiss: (id) =>
    set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
  clear: () => set({ toasts: [] }),
}));

// Convenience helpers
export const toast = {
  success: (title: string, body?: string) =>
    useToastStore.getState().push({ kind: "success", title, body }),
  error: (title: string, body?: string) =>
    useToastStore.getState().push({ kind: "error", title, body, ttl: 8000 }),
  info: (title: string, body?: string) =>
    useToastStore.getState().push({ kind: "info", title, body }),
};
