"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/shared/page-header";
import {
  getObsidianHealth,
  exportAllReposToObsidian,
  syncObsidianNotes,
} from "@/lib/api";
import type {
  ObsidianHealth,
  ObsidianBulkResult,
  ObsidianSyncResult,
} from "@/types";

export default function ObsidianPage() {
  const [health, setHealth] = useState<ObsidianHealth | null>(null);
  const [exportResult, setExportResult] = useState<ObsidianBulkResult | null>(
    null,
  );
  const [syncResult, setSyncResult] = useState<ObsidianSyncResult | null>(null);
  const [isExporting, setIsExporting] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [exportLimit, setExportLimit] = useState<number | "">("");

  const refresh = async () => {
    try {
      const h = await getObsidianHealth();
      setHealth(h);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const handleExport = async () => {
    setIsExporting(true);
    try {
      const r = await exportAllReposToObsidian(
        typeof exportLimit === "number" ? exportLimit : undefined,
      );
      setExportResult(r);
    } catch (err) {
      console.error(err);
    } finally {
      setIsExporting(false);
    }
  };

  const handleSync = async () => {
    setIsSyncing(true);
    try {
      const r = await syncObsidianNotes();
      setSyncResult(r);
    } catch (err) {
      console.error(err);
    } finally {
      setIsSyncing(false);
    }
  };

  return (
    <div className="space-y-12">
      <PageHeader
        eyebrow="Folio § Vault"
        folio="No. 07"
        title="Companion to the vault"
        description="Mirror the catalogue into your Obsidian vault — repositories as notes, relations as wikilinks, reports as publications. User notes flow back into the chat."
      />

      {/* Connection status */}
      <section className="rounded-sm border border-border/60 bg-card/40 p-5">
        <p className="eyebrow text-muted-foreground/70">Connection</p>
        <div className="mt-3 flex flex-wrap items-baseline gap-x-8 gap-y-2">
          <Stat
            label="Configured"
            value={health?.enabled ? "yes" : "no"}
            ok={health?.enabled}
          />
          <Stat
            label="Transport"
            value={health?.transport ?? "—"}
            ok={health?.transport && health.transport !== "none"}
          />
          <Stat
            label="API ping"
            value={health?.ping?.status ?? "—"}
            ok={health?.ping?.status === "ok"}
          />
          {health?.ping?.version && (
            <Stat
              label="Plugin"
              value={`v${health.ping.version}`}
              ok
            />
          )}
          <Stat label="Root folder" value={health?.root_folder ?? "—"} />
        </div>
        {health?.ping?.error && (
          <p className="mt-3 font-mono text-[11px] text-destructive/85">
            {health.ping.error}
          </p>
        )}
      </section>

      {!health?.enabled && (
        <section className="rounded-sm border border-amber/30 bg-amber/5 p-5">
          <p className="eyebrow text-amber">Setup required</p>
          <ol className="mt-3 list-decimal space-y-2 pl-5 font-serif text-[14px] leading-relaxed text-foreground/85">
            <li>
              Install the{" "}
              <code className="font-mono text-[12px] text-amber">
                Local REST API
              </code>{" "}
              community plugin in Obsidian and enable it.
            </li>
            <li>
              In the plugin settings, copy the bearer token and the HTTPS URL
              (default <code className="font-mono text-[12px]">https://127.0.0.1:27124</code>).
            </li>
            <li>
              Add to your backend{" "}
              <code className="font-mono text-[12px] text-amber">.env</code>:
              <pre className="mt-2 rounded-sm border border-border/60 bg-background/60 p-3 font-mono text-[11px] leading-relaxed text-foreground/90">
{`OBSIDIAN_VAULT_PATH=/Users/you/Obsidian/MyVault
OBSIDIAN_API_URL=https://127.0.0.1:27124
OBSIDIAN_API_TOKEN=<token from the plugin>
OBSIDIAN_ROOT_FOLDER=Stargraph`}
              </pre>
            </li>
            <li>Restart the backend and refresh this page.</li>
          </ol>
        </section>
      )}

      {/* Export all repos */}
      <section className="grid gap-6 md:grid-cols-2">
        <div className="rounded-sm border border-border/60 bg-card/40 p-5">
          <p className="eyebrow text-muted-foreground/70">Action</p>
          <h2 className="mt-2 font-display text-2xl font-light italic text-foreground">
            Export the catalogue
          </h2>
          <p className="mt-3 font-serif text-[13px] italic leading-relaxed text-muted-foreground">
            Write every starred repo to <code className="font-mono text-[12px]">{health?.root_folder ?? "Stargraph"}/Repos/</code> with
            frontmatter and wikilinks to related entries. Idempotent — safe to re-run.
          </p>

          <div className="mt-5 flex items-center gap-3">
            <label className="flex items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
                Limit
              </span>
              <input
                type="number"
                min={1}
                placeholder="all"
                value={exportLimit}
                onChange={(e) =>
                  setExportLimit(
                    e.target.value ? parseInt(e.target.value, 10) : "",
                  )
                }
                className="w-20 border-0 border-b border-border/60 bg-transparent pb-0.5 font-mono text-[12px] tabular text-foreground focus:border-amber focus:outline-none"
              />
            </label>
            <button
              onClick={handleExport}
              disabled={isExporting || !health?.enabled}
              className="rounded-sm border border-amber/60 bg-amber/10 px-4 py-2 font-mono text-[11px] uppercase tracking-[0.22em] text-amber transition-colors hover:bg-amber/20 disabled:opacity-40 disabled:hover:bg-amber/10"
            >
              {isExporting ? "Writing…" : "Export ▸"}
            </button>
          </div>

          {exportResult && (
            <div className="mt-5 border-t border-border/60 pt-3">
              <Row label="Exported" value={String(exportResult.exported ?? 0)} />
              <Row label="Errors" value={String(exportResult.errors ?? 0)} />
              <Row label="Total" value={String(exportResult.total ?? 0)} />
            </div>
          )}
        </div>

        {/* Sync user notes back */}
        <div className="rounded-sm border border-border/60 bg-card/40 p-5">
          <p className="eyebrow text-muted-foreground/70">Action</p>
          <h2 className="mt-2 font-display text-2xl font-light italic text-foreground">
            Sync your annotations
          </h2>
          <p className="mt-3 font-serif text-[13px] italic leading-relaxed text-muted-foreground">
            Index any user-authored notes under{" "}
            <code className="font-mono text-[12px]">{health?.root_folder ?? "Stargraph"}/Notes/</code>{" "}
            into Pinecone so the chat can cite them.
          </p>

          <div className="mt-5">
            <button
              onClick={handleSync}
              disabled={isSyncing || !health?.enabled}
              className="rounded-sm border border-celestial/60 bg-celestial/10 px-4 py-2 font-mono text-[11px] uppercase tracking-[0.22em] text-celestial transition-colors hover:bg-celestial/20 disabled:opacity-40"
            >
              {isSyncing ? "Indexing…" : "Index ↻"}
            </button>
          </div>

          {syncResult && (
            <div className="mt-5 border-t border-border/60 pt-3">
              <Row label="Indexed" value={String(syncResult.indexed ?? 0)} />
              <Row label="Skipped" value={String(syncResult.skipped ?? 0)} />
              <Row label="Files found" value={String(syncResult.found ?? 0)} />
              {syncResult.reason && (
                <Row label="Reason" value={syncResult.reason} />
              )}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

function Stat({
  label,
  value,
  ok,
}: {
  label: string;
  value: string;
  ok?: boolean | string | null;
}) {
  const dotColor =
    ok === undefined || ok === null
      ? "bg-muted-foreground/40"
      : ok
        ? "bg-success"
        : "bg-destructive";
  return (
    <div className="flex items-baseline gap-2">
      <span
        className={`inline-block h-1.5 w-1.5 translate-y-[-1px] rounded-full ${dotColor}`}
        aria-hidden
      />
      <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
        {label}
      </span>
      <span className="font-mono text-[11px] tabular text-foreground">
        {value}
      </span>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-border/30 py-1.5">
      <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
        {label}
      </span>
      <span className="font-mono text-[11px] tabular text-foreground/85">
        {value}
      </span>
    </div>
  );
}
