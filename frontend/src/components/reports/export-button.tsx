"use client";

import { useState } from "react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { exportReport } from "@/lib/api";

interface ExportButtonProps {
  reportId: string;
}

export function ExportButton({ reportId }: ExportButtonProps) {
  const [isExporting, setIsExporting] = useState(false);

  const handleExport = async (format: "md" | "html") => {
    setIsExporting(true);
    try {
      const blob = await exportReport(reportId, format);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `report-${reportId}.${format}`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      console.error("Export failed:", error);
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        disabled={isExporting}
        className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber disabled:opacity-40"
      >
        {isExporting ? "Exporting…" : "Export ↓"}
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align="end"
        className="font-mono text-[11px] uppercase tracking-[0.12em]"
      >
        <DropdownMenuItem onClick={() => handleExport("md")}>
          Markdown · .md
        </DropdownMenuItem>
        <DropdownMenuItem onClick={() => handleExport("html")}>
          HTML · .html
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
