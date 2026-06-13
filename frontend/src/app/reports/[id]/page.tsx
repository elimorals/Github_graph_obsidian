"use client";

import { useEffect, useState, use } from "react";
import Link from "next/link";
import { PageHeader } from "@/components/shared/page-header";
import { ReportViewer } from "@/components/reports/report-viewer";
import { ExportButton } from "@/components/reports/export-button";
import { getReport } from "@/lib/api";
import type { ReportDetail } from "@/types";

interface ReportDetailPageProps {
  params: Promise<{ id: string }>;
}

export default function ReportDetailPage({ params }: ReportDetailPageProps) {
  const { id } = use(params);
  const [report, setReport] = useState<ReportDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getReport(id)
      .then(setReport)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) {
    return (
      <div className="flex h-[60vh] items-center justify-center">
        <p className="eyebrow text-muted-foreground/70">Loading…</p>
      </div>
    );
  }

  if (!report) {
    return (
      <div className="flex h-[60vh] flex-col items-center justify-center text-center">
        <p className="eyebrow text-muted-foreground/70">Not found</p>
        <p className="mt-3 font-serif text-[14px] italic text-muted-foreground">
          This publication is not in the archive.
        </p>
        <Link
          href="/reports"
          className="mt-6 font-mono text-[11px] uppercase tracking-[0.18em] text-amber transition-colors hover:underline"
        >
          ← Back to archive
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-10">
      <PageHeader
        eyebrow={`Folio § Publication · ${report.report_type.replace("_", " ")}`}
        folio={new Date(report.created_at).toISOString().slice(0, 10)}
        title={report.title}
        description={`Composed ${new Date(report.created_at).toLocaleString()}.`}
        actions={
          <div className="flex gap-2">
            <Link
              href="/reports"
              className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber"
            >
              ← Archive
            </Link>
            <ExportButton reportId={report.id} />
          </div>
        }
      />

      <ReportViewer content={report.content} />
    </div>
  );
}
