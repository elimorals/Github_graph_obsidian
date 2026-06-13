"use client";

import { useEffect } from "react";

export default function ChatError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("[discourse] error:", error);
  }, [error]);

  return (
    <div className="flex min-h-[60vh] flex-col items-start gap-5">
      <p className="eyebrow text-destructive">Discourse interrupted</p>
      <h1 className="font-display text-3xl font-light italic text-foreground">
        The conversation hit a snag.
      </h1>
      <p className="max-w-lg font-serif text-[14px] italic text-muted-foreground">
        {error.message}
      </p>
      <button
        onClick={reset}
        className="rounded-sm border border-amber/60 bg-amber/10 px-4 py-2 font-mono text-[11px] uppercase tracking-[0.22em] text-amber transition-colors hover:bg-amber/20"
      >
        Resume conversation
      </button>
    </div>
  );
}
