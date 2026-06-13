"use client";

import { useEffect } from "react";

interface ErrorBoundaryProps {
  error: Error & { digest?: string };
  reset: () => void;
}

export default function GlobalError({ error, reset }: ErrorBoundaryProps) {
  useEffect(() => {
    console.error("[stargraph] route error:", error);
  }, [error]);

  return (
    <div className="flex min-h-[60vh] flex-col items-start gap-6 animate-fade-up">
      <p className="eyebrow text-destructive">Anomaly</p>
      <h1 className="font-display text-4xl font-light italic leading-tight text-foreground">
        The instrument has faltered.
      </h1>
      <p className="max-w-xl font-serif text-[15px] italic leading-relaxed text-muted-foreground">
        An unhandled error reached the outer atmosphere of this page. The atlas
        itself remains intact; you may attempt to redraw this section.
      </p>

      <pre className="max-w-2xl overflow-x-auto rounded-sm border border-destructive/30 bg-destructive/5 p-4 font-mono text-[11px] leading-relaxed text-destructive/90">
        {error.message}
        {error.digest && `\n\ndigest · ${error.digest}`}
      </pre>

      <div className="mt-2 flex gap-2">
        <button
          onClick={reset}
          className="rounded-sm border border-amber/60 bg-amber/10 px-4 py-2 font-mono text-[11px] uppercase tracking-[0.22em] text-amber transition-colors hover:bg-amber/20"
        >
          Retry ↻
        </button>
        <a
          href="/"
          className="rounded-sm border border-border/60 px-4 py-2 font-mono text-[11px] uppercase tracking-[0.22em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber"
        >
          Return to atlas
        </a>
      </div>
    </div>
  );
}
