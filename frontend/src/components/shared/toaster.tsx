"use client";

import { useToastStore, type ToastKind } from "@/lib/stores/toast-store";

const KIND_STYLES: Record<ToastKind, { border: string; accent: string; glyph: string }> = {
  success: {
    border: "border-success/40 bg-success/5",
    accent: "text-success",
    glyph: "✓",
  },
  error: {
    border: "border-destructive/40 bg-destructive/5",
    accent: "text-destructive",
    glyph: "✕",
  },
  info: {
    border: "border-celestial/40 bg-celestial/5",
    accent: "text-celestial",
    glyph: "✦",
  },
};

export function Toaster() {
  const toasts = useToastStore((s) => s.toasts);
  const dismiss = useToastStore((s) => s.dismiss);

  if (toasts.length === 0) return null;

  return (
    <div className="pointer-events-none fixed bottom-6 right-6 z-[80] flex flex-col gap-2 sm:max-w-sm">
      {toasts.map((t) => {
        const style = KIND_STYLES[t.kind];
        return (
          <div
            key={t.id}
            className={`pointer-events-auto rounded-sm border ${style.border} bg-card px-4 py-3 shadow-lg animate-fade-up`}
            role="status"
          >
            <div className="flex items-start gap-3">
              <span className={`mt-0.5 font-display text-lg italic leading-none ${style.accent}`}>
                {style.glyph}
              </span>
              <div className="flex-1 min-w-0">
                <p className={`eyebrow ${style.accent}`}>{t.title}</p>
                {t.body && (
                  <p className="mt-1 font-serif text-[13px] italic leading-relaxed text-foreground/85">
                    {t.body}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismiss(t.id)}
                className="font-mono text-[11px] text-muted-foreground transition-colors hover:text-foreground"
                aria-label="Dismiss"
              >
                ✕
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}
