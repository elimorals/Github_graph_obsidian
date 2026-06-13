"use client";

import { useEffect, useState } from "react";
import { useGraphStore } from "@/lib/stores/graph-store";
import { getNeighbors } from "@/lib/api";
import type { NeighborResult } from "@/types";

const RELATION_GLYPH: Record<string, string> = {
  complementary: "+",
  alternative: "≠",
  builds_on: "↑",
  integrates_with: "↔",
};

export function NodePanel() {
  const { selectedNode, selectNode } = useGraphStore();
  const [neighbors, setNeighbors] = useState<NeighborResult | null>(null);

  useEffect(() => {
    if (!selectedNode) {
      setNeighbors(null);
      return;
    }

    getNeighbors(selectedNode.id)
      .then(setNeighbors)
      .catch(() => setNeighbors(null));
  }, [selectedNode]);

  if (!selectedNode) return null;

  const [owner, name] = (selectedNode.full_name || "").split("/");

  return (
    <aside className="w-80 shrink-0 overflow-y-auto rounded-sm border border-border/60 bg-card/40 p-5 animate-fade-up">
      {/* Folio header */}
      <div className="flex items-baseline justify-between">
        <p className="eyebrow text-muted-foreground/70">Catalogue entry</p>
        <button
          onClick={() => selectNode(null)}
          className="font-mono text-[11px] text-muted-foreground transition-colors hover:text-amber"
          aria-label="Close"
        >
          ✕
        </button>
      </div>

      <div className="mt-2 rule-line" />

      {/* Identifier */}
      <div className="mt-5">
        <p className="font-mono text-folio text-muted-foreground/70 tabular">
          {selectedNode.id.slice(0, 8)}
        </p>
        <h2 className="mt-2 font-display text-2xl font-light italic leading-tight text-foreground">
          {name || selectedNode.full_name}
        </h2>
        {owner && (
          <p className="mt-1 font-mono text-[12px] tracking-wider text-muted-foreground">
            <span className="text-muted-foreground/50">by</span>{" "}
            <a
              href={`https://github.com/${owner}`}
              target="_blank"
              rel="noopener noreferrer"
              className="text-celestial hover:underline"
            >
              {owner}
            </a>
          </p>
        )}
      </div>

      {/* Attributes */}
      <dl className="mt-6 space-y-3">
        <Row label="Language" value={selectedNode.language ?? "—"} />
        <Row label="Stars" value={selectedNode.stars.toLocaleString()} tabular />
        <Row label="Category" value={selectedNode.category ?? "Other"} />
        {selectedNode.complexity && (
          <Row label="Complexity" value={selectedNode.complexity} />
        )}
      </dl>

      {/* Description */}
      {(selectedNode.summary || selectedNode.description) && (
        <>
          <div className="my-5 rule-line" />
          <p className="eyebrow text-muted-foreground/70">Annotation</p>
          <p className="mt-2 font-serif text-[13px] italic leading-relaxed text-foreground/85">
            {selectedNode.summary || selectedNode.description}
          </p>
        </>
      )}

      {/* Open on GitHub */}
      <a
        href={`https://github.com/${selectedNode.full_name}`}
        target="_blank"
        rel="noopener noreferrer"
        className="mt-5 block w-full rounded-sm border border-border/60 px-3 py-2 text-center font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber"
      >
        Open on GitHub ↗
      </a>

      {/* Neighbors */}
      {neighbors && neighbors.neighbors.length > 0 && (
        <>
          <div className="my-5 rule-line" />
          <div className="flex items-baseline justify-between">
            <p className="eyebrow text-muted-foreground/70">Constellation</p>
            <p className="font-mono text-folio text-muted-foreground/70 tabular">
              {neighbors.neighbors.length}
            </p>
          </div>

          <ul className="mt-3 space-y-2.5">
            {neighbors.neighbors.map((n, i) => (
              <li
                key={n.repo.id}
                className="border-l border-border/50 pl-3 transition-colors hover:border-amber"
              >
                <div className="flex items-baseline justify-between gap-2">
                  <p className="font-mono text-[11px] text-foreground/85">
                    <span className="text-muted-foreground/50 mr-1">
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    {n.repo.full_name}
                  </p>
                  <span className="shrink-0 font-mono text-[10px] tabular text-amber/80">
                    {(n.relation.strength * 100).toFixed(0)}%
                  </span>
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-celestial">
                    {RELATION_GLYPH[n.relation.type] ?? "·"}{" "}
                    {n.relation.type.replace("_", " ")}
                  </span>
                </div>
                {n.relation.reasoning && (
                  <p className="mt-1 font-serif text-[12px] italic leading-relaxed text-muted-foreground">
                    {n.relation.reasoning}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </aside>
  );
}

function Row({
  label,
  value,
  tabular,
}: {
  label: string;
  value: string | number;
  tabular?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-border/30 pb-2">
      <dt className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
        {label}
      </dt>
      <dd
        className={`font-serif text-[13px] text-foreground ${tabular ? "tabular" : ""}`}
      >
        {value}
      </dd>
    </div>
  );
}
