"use client";

import { useEffect, useRef } from "react";
import cytoscape, { type Core } from "cytoscape";
import coseBilkent from "cytoscape-cose-bilkent";
import { useGraphStore } from "@/lib/stores/graph-store";
import { setActiveGraph } from "@/lib/graph-export";

if (typeof window !== "undefined") {
  cytoscape.use(coseBilkent);
}

// Celestial palette — warm amber for AI/LLM, cool blues for web/frontend,
// sage for backend/data, coral for security/data-eng.
const CATEGORY_COLORS: Record<string, string> = {
  "AI/ML": "#E8C476",
  LLM: "#F0D69E",
  "Web Framework": "#7C9DBF",
  Frontend: "#9CB8D2",
  Backend: "#A0C77E",
  DevOps: "#D4A85A",
  "CLI Tool": "#9F9A83",
  "Data Engineering": "#D4736B",
  Database: "#7DA59E",
  Security: "#C46B61",
  Testing: "#B5C77E",
  Mobile: "#B89BD4",
  Blockchain: "#D4B68B",
  "Game Dev": "#D67EA5",
  Desktop: "#85A8C2",
  Visualization: "#E8C476",
  Documentation: "#C2BCAE",
  Other: "#6F7283",
};

const EDGE_COLORS: Record<string, string> = {
  complementary: "#7C9DBF",
  alternative: "#D4736B",
  builds_on: "#A0C77E",
  integrates_with: "#E8C476",
};

// Layouts: cose-bilkent is prettier but ~6x slower than cose. Switch over a
// threshold so the canvas stays usable on large catalogues.
const HEAVY_LAYOUT_THRESHOLD = 400;

export function GraphCanvas() {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const { nodes, edges, selectNode } = useGraphStore();

  useEffect(() => {
    if (!containerRef.current || nodes.length === 0) return;

    const useLightLayout = nodes.length > HEAVY_LAYOUT_THRESHOLD;

    const cy = cytoscape({
      container: containerRef.current,
      elements: [
        ...nodes.map((n) => ({
          data: {
            id: n.id,
            label: n.full_name.split("/")[1] || n.full_name,
            fullName: n.full_name,
            category: n.category,
            stars: n.stars,
            color: CATEGORY_COLORS[n.category ?? "Other"] || CATEGORY_COLORS.Other,
          },
        })),
        ...edges.map((e, i) => ({
          data: {
            id: `e-${i}`,
            source: e.source,
            target: e.target,
            type: e.type,
            strength: e.strength,
            reasoning: e.reasoning,
            color: EDGE_COLORS[e.type] || "#6F7283",
          },
        })),
      ],
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            "background-color": "data(color)",
            "background-opacity": 0.92,
            "border-width": 1,
            "border-color": "data(color)",
            "border-opacity": 0.6,
            width: "mapData(stars, 0, 8000, 14, 56)",
            height: "mapData(stars, 0, 8000, 14, 56)",
            "font-family": "var(--font-mono), monospace",
            "font-size": "9px",
            "font-weight": 400,
            "text-valign": "bottom",
            "text-margin-y": 6,
            "text-transform": "uppercase",
            "text-outline-width": 2,
            "text-outline-color": "#0E1015",
            color: "#F1E9D5",
            "letter-spacing": 1,
          },
        },
        {
          selector: "edge",
          style: {
            "line-color": "data(color)",
            width: "mapData(strength, 0, 1, 0.6, 2.2)",
            "curve-style": "unbundled-bezier",
            "control-point-distances": [-12],
            "control-point-weights": [0.5],
            opacity: 0.4,
            "line-opacity": 0.5,
          },
        },
        {
          selector: "node:selected",
          style: {
            "border-width": 2,
            "border-color": "#E8C476",
            "border-opacity": 1,
            "overlay-color": "#E8C476",
            "overlay-opacity": 0.12,
            "overlay-padding": 6,
          },
        },
        {
          selector: "node:active",
          style: {
            "overlay-opacity": 0.05,
          },
        },
        {
          selector: "edge.highlighted",
          style: {
            opacity: 0.9,
            width: 2,
          },
        },
      ],
      layout: (useLightLayout
        ? {
            name: "cose",
            animate: false,
            nodeRepulsion: () => 9000,
            idealEdgeLength: () => 140,
            randomize: true,
          }
        : {
            name: "cose-bilkent",
            animate: false,
            nodeDimensionsIncludeLabels: true,
            idealEdgeLength: 160,
            nodeRepulsion: 9000,
            gravity: 0.22,
          }) as cytoscape.LayoutOptions,
      wheelSensitivity: 0.2,
      minZoom: 0.2,
      maxZoom: 3,
    });

    cy.on("tap", "node", (evt) => {
      const nodeData = evt.target.data();
      const fullNode = nodes.find((n) => n.id === nodeData.id);
      if (fullNode) selectNode(fullNode);
    });

    cy.on("tap", (evt) => {
      if (evt.target === cy) selectNode(null);
    });

    cyRef.current = cy;
    setActiveGraph(cy);

    return () => {
      setActiveGraph(null);
      cy.destroy();
      cyRef.current = null;
    };
  }, [nodes, edges, selectNode]);

  return (
    <div className="relative h-full w-full overflow-hidden rounded-sm border border-border/60">
      {/* Corner markers — editorial decoration */}
      <span className="pointer-events-none absolute left-3 top-3 z-10 font-mono text-folio text-muted-foreground/50">
        ◯ canvas
      </span>
      <span className="pointer-events-none absolute right-3 top-3 z-10 font-mono text-folio text-muted-foreground/50 tabular">
        {nodes.length} ★ · {edges.length} —
      </span>
      <span className="pointer-events-none absolute bottom-3 right-3 z-10 font-mono text-folio text-muted-foreground/50">
        scroll · pan · click
      </span>

      <div
        ref={containerRef}
        className="h-full w-full"
        style={{
          background:
            "radial-gradient(ellipse at center, hsl(225 19% 11%) 0%, hsl(225 18% 7%) 100%)",
        }}
      />
    </div>
  );
}
