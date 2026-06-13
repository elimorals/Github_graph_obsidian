"use client";

import { useEffect } from "react";
import Link from "next/link";
import { PageHeader } from "@/components/shared/page-header";
import { ReportGenerator } from "@/components/reports/report-generator";
import { ReportViewer } from "@/components/reports/report-viewer";
import { listReports, streamReport } from "@/lib/api";
import { useReportStore } from "@/lib/stores/report-store";
import { toast } from "@/lib/stores/toast-store";
import type { ReportType } from "@/types";

export default function ReportsPage() {
  const {
    reports,
    streamingContent,
    isGenerating,
    generatingReportId,
    setReports,
    startGeneration,
    appendContent,
    finishGeneration,
    clearGeneration,
  } = useReportStore();

  useEffect(() => {
    listReports().then(setReports).catch(console.error);
  }, [setReports]);

  const handleGenerate = (type: ReportType, focusAreas?: string[]) => {
    startGeneration();
    const { startStream } = streamReport(type, focusAreas);

    startStream(
      (chunk) => appendContent(chunk),
      (reportId) => {
        finishGeneration(reportId);
        listReports().then(setReports).catch(console.error);
        toast.success(
          "Publication ready",
          `${type.replace("_", " ")} composed.`,
        );
      },
      (error) => {
        appendContent(`\n\nError: ${error.message}`);
        finishGeneration("");
        toast.error("Composition failed", error.message);
      },
    );
  };

  return (
    <div className="space-y-12">
      <PageHeader
        eyebrow="Folio § Publications"
        folio="No. 04"
        title="The publishing house"
        description="Commission a new publication — landscape, project ideas, stack combinations, or gap analysis. The composer streams prose; the archive keeps a copy."
        actions={
          generatingReportId ? (
            <Link
              href={`/reports/${generatingReportId}`}
              className="rounded-sm border border-amber/60 bg-amber/10 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-amber transition-colors hover:bg-amber/20"
            >
              Open ↗
            </Link>
          ) : isGenerating ? (
            <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-amber/70">
              composing…
            </span>
          ) : undefined
        }
      />

      <div className="grid gap-10 md:grid-cols-3">
        {/* Sidebar: generator + index */}
        <div className="space-y-8 md:col-span-1">
          <ReportGenerator
            onGenerate={handleGenerate}
            isGenerating={isGenerating}
          />

          <section>
            <div className="flex items-baseline justify-between">
              <p className="eyebrow text-muted-foreground/70">Archive</p>
              <p className="font-mono text-folio text-muted-foreground/60 tabular">
                {reports.length}
              </p>
            </div>

            <ol className="mt-4 space-y-1">
              {reports.length === 0 ? (
                <li className="rounded-sm border border-dashed border-border/40 px-3 py-6 text-center">
                  <p className="font-serif text-[12px] italic text-muted-foreground">
                    No publications yet.
                  </p>
                </li>
              ) : (
                reports.map((r, i) => (
                  <li key={r.id}>
                    <Link
                      href={`/reports/${r.id}`}
                      className="group flex items-baseline gap-3 border-b border-border/30 py-3 transition-colors hover:border-amber/40"
                    >
                      <span className="font-mono text-folio tabular text-muted-foreground/50">
                        {String(i + 1).padStart(2, "0")}
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-serif text-[13px] leading-tight text-foreground/90 transition-colors group-hover:text-amber">
                          {r.title}
                        </p>
                        <div className="mt-1 flex items-baseline justify-between">
                          <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
                            {r.report_type.replace("_", " ")}
                          </p>
                          <p className="font-mono text-[10px] tabular text-muted-foreground/50">
                            {new Date(r.created_at)
                              .toISOString()
                              .slice(0, 10)}
                          </p>
                        </div>
                      </div>
                    </Link>
                  </li>
                ))
              )}
            </ol>
          </section>
        </div>

        {/* Main column: live stream or empty state */}
        <div className="md:col-span-2">
          {isGenerating || streamingContent ? (
            <div className="space-y-4">
              <div className="flex items-baseline justify-between">
                <p className="eyebrow text-muted-foreground/70">
                  Composing — live
                </p>
                <button
                  onClick={clearGeneration}
                  disabled={isGenerating}
                  className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:text-amber disabled:opacity-40"
                >
                  Clear
                </button>
              </div>
              <ReportViewer content={streamingContent} />
            </div>
          ) : (
            <div className="flex min-h-[420px] flex-col items-center justify-center rounded-sm border border-dashed border-border/50 text-center">
              <p className="eyebrow text-muted-foreground/70">Empty press</p>
              <p className="mt-3 max-w-sm font-serif text-[14px] italic leading-relaxed text-muted-foreground">
                Pick a genre at left and press <em>Commission</em>. The
                publication will stream into this column in real time.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
