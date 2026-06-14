"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/shared/page-header";
import { Progress } from "@/components/ui/progress";
import { getSyncStatus, triggerSync, getHealth, cancelSync } from "@/lib/api";
import { toast } from "@/lib/stores/toast-store";
import type { SyncStatus, HealthStatus } from "@/types";

const PIPELINE_STAGES: { numeral: string; title: string; blurb: string }[] = [
  {
    numeral: "I",
    title: "Fetch",
    blurb:
      "Pull starred metadata and README contents from GitHub, page by page.",
  },
  {
    numeral: "II",
    title: "Extract",
    blurb:
      "Read dependency manifests and entry-points to infer the tech stack.",
  },
  {
    numeral: "III",
    title: "Classify",
    blurb:
      "Claude Haiku writes a summary, categories, capabilities and complexity.",
  },
  {
    numeral: "IV",
    title: "Embed",
    blurb:
      "OpenAI text-embedding-3-large vectorises identity, content, and integration.",
  },
  {
    numeral: "V",
    title: "Index",
    blurb:
      "Store vectors in three Pinecone namespaces; metadata into Postgres.",
  },
  {
    numeral: "VI",
    title: "Relate",
    blurb:
      "Claude Sonnet classifies the closest pairs as complementary, alternative, builds-on, or integrates-with.",
  },
];

export default function SyncPage() {
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [isTriggering, setIsTriggering] = useState(false);

  const refresh = async () => {
    try {
      const [s, h] = await Promise.all([getSyncStatus(), getHealth()]);
      setStatus(s);
      setHealth(h);
    } catch (error) {
      console.error("Failed to refresh status:", error);
    }
  };

  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleTrigger = async (incremental: boolean) => {
    setIsTriggering(true);
    try {
      await triggerSync(incremental);
      await refresh();
      toast.info(
        "Sync triggered",
        incremental ? "Pulling new stars only." : "Full re-sync in progress.",
      );
    } catch (error) {
      console.error("Failed to trigger sync:", error);
      toast.error(
        "Could not trigger sync",
        error instanceof Error ? error.message : String(error),
      );
    } finally {
      setIsTriggering(false);
    }
  };

  const handleCancel = async () => {
    try {
      await cancelSync();
      toast.info(
        "Cancel requested",
        "The worker will stop after the current repo.",
      );
    } catch (err) {
      toast.error(
        "Could not request cancel",
        err instanceof Error ? err.message : String(err),
      );
    }
  };

  const isRunning =
    status?.status === "running" || status?.status === "processing";
  const progress =
    status?.total && status?.processed
      ? (status.processed / status.total) * 100
      : isRunning
        ? 10
        : 0;

  const stateStyle =
    status?.status === "completed"
      ? "text-success"
      : status?.status === "running" || status?.status === "processing"
        ? "text-amber animate-pulse"
        : status?.status === "failed"
          ? "text-destructive"
          : "text-muted-foreground";

  return (
    <div className="space-y-12">
      <PageHeader
        eyebrow="Folio § Telemetry"
        folio="No. 05"
        title="Observatory instruments"
        description="Sync the starred catalogue from GitHub, vectorise it, and rebuild the constellation map. The pipeline is idempotent and incremental by default."
        actions={
          <div className="flex flex-wrap gap-2">
            {isRunning ? (
              <button
                onClick={handleCancel}
                className="rounded-sm border border-destructive/60 bg-destructive/10 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-destructive transition-colors hover:bg-destructive/20"
              >
                Cancel ✕
              </button>
            ) : null}
            <button
              onClick={() => handleTrigger(true)}
              disabled={isRunning || isTriggering}
              className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber disabled:opacity-40 disabled:hover:border-border/60 disabled:hover:text-muted-foreground"
            >
              Incremental
            </button>
            <button
              onClick={() => handleTrigger(false)}
              disabled={isRunning || isTriggering}
              className="rounded-sm border border-amber/60 bg-amber/10 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-amber transition-colors hover:bg-amber/20 disabled:opacity-40 disabled:hover:bg-amber/10"
            >
              Full re-sync
            </button>
          </div>
        }
      />

      <div className="grid gap-10 md:grid-cols-2">
        {/* Current state */}
        <section className="animate-fade-up">
          <p className="eyebrow text-muted-foreground">Current state</p>

          <div className="mt-4 flex items-baseline justify-between">
            <p
              className={`font-display text-3xl font-light italic leading-none ${stateStyle}`}
            >
              {status?.status ?? "unknown"}
            </p>
            {isRunning && (
              <p className="font-mono text-folio text-amber tabular">
                {Math.round(progress)}%
              </p>
            )}
          </div>

          {isRunning && (
            <div className="mt-4">
              <Progress value={progress} />
            </div>
          )}

          <div className="mt-8 grid grid-cols-3 gap-x-6 border-t border-border/60 pt-5">
            <Stat label="Added" value={status?.repos_added ?? 0} />
            <Stat label="Updated" value={status?.repos_updated ?? 0} />
            <Stat label="Removed" value={status?.repos_removed ?? 0} />
          </div>

          <div className="mt-6 space-y-2 border-t border-border/60 pt-5">
            <Row
              label="Started"
              value={
                status?.started_at
                  ? new Date(status.started_at).toLocaleString()
                  : "—"
              }
            />
            <Row
              label="Finished"
              value={
                status?.finished_at
                  ? new Date(status.finished_at).toLocaleString()
                  : "—"
              }
            />
          </div>

          {status?.error_message && (
            <div className="mt-5 rounded-sm border border-destructive/40 bg-destructive/5 p-3">
              <p className="eyebrow text-destructive">Pipeline error</p>
              <p className="mt-1 font-mono text-[11px] text-destructive/90">
                {status.error_message}
              </p>
            </div>
          )}
        </section>

        {/* Infrastructure */}
        <section className="animate-fade-up [animation-delay:120ms]">
          <p className="eyebrow text-muted-foreground">Infrastructure</p>

          <ul className="mt-5 space-y-3">
            <Instrument
              label="API"
              value={health?.status}
              ok={health?.status === "ok"}
              tier="local"
            />
            <Instrument
              label="Postgres"
              value={health?.db}
              ok={health?.db === "ok"}
              tier="local"
            />
            <Instrument
              label="Redis"
              value={health?.redis}
              ok={health?.redis === "ok"}
              tier="local"
            />
            <Instrument
              label="Pinecone"
              value="not measured"
              ok={null}
              tier="remote"
              hint="health check not wired"
            />
            <Instrument
              label="GitHub"
              value="not measured"
              ok={null}
              tier="remote"
              hint="health check not wired"
            />
            <Instrument
              label="Anthropic"
              value="not measured"
              ok={null}
              tier="remote"
              hint="health check not wired"
            />
            <Instrument
              label="OpenAI"
              value="not measured"
              ok={null}
              tier="remote"
              hint="health check not wired"
            />
          </ul>
        </section>
      </div>

      {/* Pipeline anatomy */}
      <section className="animate-fade-up [animation-delay:200ms]">
        <div className="flex items-baseline justify-between">
          <p className="eyebrow text-muted-foreground">Pipeline anatomy</p>
          <p className="font-mono text-folio text-muted-foreground/70">
            Six stages
          </p>
        </div>

        <ol className="mt-6 grid gap-px overflow-hidden rounded-sm border border-border/70 bg-border/70 md:grid-cols-3">
          {PIPELINE_STAGES.map((s) => (
            <li
              key={s.numeral}
              className="flex flex-col gap-3 bg-background p-5"
            >
              <div className="flex items-baseline justify-between">
                <span className="font-mono text-folio text-muted-foreground/60">
                  Stage {s.numeral}
                </span>
                <span className="font-mono text-folio text-amber/70 tabular">
                  {s.numeral}.
                </span>
              </div>
              <h3 className="font-display text-xl font-light italic leading-none text-foreground">
                {s.title}
              </h3>
              <p className="font-serif text-[12px] leading-relaxed text-muted-foreground">
                {s.blurb}
              </p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <p className="font-display text-3xl font-light italic leading-none text-foreground tabular">
        {value.toLocaleString()}
      </p>
      <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
        {label}
      </p>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
        {label}
      </span>
      <span className="font-mono text-[11px] tabular text-foreground/85">
        {value}
      </span>
    </div>
  );
}

function Instrument({
  label,
  value,
  ok,
  tier,
  hint,
}: {
  label: string;
  value?: string;
  ok: boolean | null;
  tier: "local" | "remote";
  hint?: string;
}) {
  const dotColor =
    ok === null
      ? "bg-muted-foreground/40"
      : ok
        ? "bg-success"
        : "bg-destructive";
  return (
    <li className="flex items-baseline justify-between gap-3 border-b border-border/30 pb-2">
      <div className="flex items-baseline gap-3">
        <span
          className={`inline-block h-1.5 w-1.5 translate-y-[-1px] rounded-full ${dotColor}`}
          aria-hidden
        />
        <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-foreground">
          {label}
        </span>
        <span className="font-mono text-[9px] uppercase tracking-[0.18em] text-muted-foreground/50">
          {tier}
        </span>
      </div>
      <div className="flex flex-col items-end">
        <span className="font-mono text-[11px] tabular text-foreground/85">
          {value ?? "unknown"}
        </span>
        {hint && (
          <span className="font-mono text-[9px] tracking-wide text-muted-foreground/60">
            {hint}
          </span>
        )}
      </div>
    </li>
  );
}
