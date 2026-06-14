"use client";

import { useEffect, useCallback, useMemo } from "react";
import { PageHeader } from "@/components/shared/page-header";
import { GraphCanvas } from "@/components/graph/graph-canvas";
import { GraphControls } from "@/components/graph/graph-controls";
import { NodePanel } from "@/components/graph/node-panel";
import { useGraphStore } from "@/lib/stores/graph-store";
import { getGraph, getClusters } from "@/lib/api";
import { exportGraphPNG, exportGraphSVG } from "@/lib/graph-export";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

export default function GraphPage() {
  const { nodes, filters, isLoading, setGraphData, setClusters, setLoading } =
    useGraphStore();

  const loadGraph = useCallback(async () => {
    setLoading(true);
    try {
      const [graphData, clusterData] = await Promise.all([
        getGraph(filters),
        getClusters(),
      ]);
      setGraphData(graphData);
      setClusters(clusterData);
    } catch (error) {
      console.error("Failed to load graph:", error);
    } finally {
      setLoading(false);
    }
  }, [filters, setGraphData, setClusters, setLoading]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  const categories = useMemo(
    () => [...new Set(nodes.map((n) => n.category).filter(Boolean) as string[])].sort(),
    [nodes],
  );

  const languages = useMemo(
    () =>
      [
        ...new Set(nodes.map((n) => n.language).filter(Boolean) as string[]),
      ].sort(),
    [nodes],
  );

  return (
    <div className="flex h-[calc(100vh-5rem)] flex-col gap-6">
      <PageHeader
        eyebrow="Folio § Constellations"
        folio="No. 03"
        title="The drawn sky"
        description={`${nodes.length.toLocaleString()} stars charted. Pan, zoom and dwell on a node to summon its catalogue entry.`}
        actions={
          nodes.length > 0 ? (
            <DropdownMenu>
              <DropdownMenuTrigger className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber">
                Export ↓
              </DropdownMenuTrigger>
              <DropdownMenuContent
                align="end"
                className="font-mono text-[11px] uppercase tracking-[0.12em]"
              >
                <DropdownMenuItem
                  onClick={() =>
                    exportGraphPNG(
                      `constellation-${new Date().toISOString().slice(0, 10)}.png`,
                    )
                  }
                >
                  PNG · raster
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={() =>
                    exportGraphSVG(
                      `constellation-${new Date().toISOString().slice(0, 10)}.svg`,
                    )
                  }
                >
                  SVG · vector
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          ) : undefined
        }
      />

      <GraphControls
        categories={categories}
        languages={languages}
        onRefresh={loadGraph}
      />

      {nodes.length >= (filters.limit ?? 300) && (
        <div className="rounded-sm border border-amber/30 bg-amber/5 px-4 py-2.5">
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-amber">
            Showing the top {nodes.length} repos
          </p>
          <p className="mt-1 font-serif text-[12px] italic text-muted-foreground">
            Refine the filters above to chart fewer, more relevant stars — large
            canvases get heavy.
          </p>
        </div>
      )}

      <div className="flex flex-1 gap-4 overflow-hidden">
        <div className="relative flex-1">
          {isLoading ? (
            <EmptyState>
              <p className="eyebrow text-muted-foreground">Drawing</p>
              <p className="mt-3 font-display text-2xl italic text-muted-foreground/80">
                charting the field…
              </p>
            </EmptyState>
          ) : nodes.length === 0 ? (
            <EmptyState>
              <p className="eyebrow text-muted-foreground">Empty sky</p>
              <p className="mt-3 max-w-sm font-serif text-[14px] italic leading-relaxed text-muted-foreground">
                No nodes to chart. Run the ingestion pipeline on the Telemetry
                page to populate the catalogue.
              </p>
            </EmptyState>
          ) : (
            <GraphCanvas />
          )}
        </div>
        <NodePanel />
      </div>
    </div>
  );
}

function EmptyState({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-full items-center justify-center rounded-sm border border-dashed border-border/50">
      <div className="text-center">{children}</div>
    </div>
  );
}
