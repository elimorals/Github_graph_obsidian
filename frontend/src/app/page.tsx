"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { PageHeader } from "@/components/shared/page-header";
import { getStats, getHealth } from "@/lib/api";
import type { AppStats, HealthStatus } from "@/types";

interface StatEntry {
  numeral: string;
  label: string;
  value: number | undefined;
  hint: string;
}

interface ExcursionEntry {
  href: string;
  numeral: string;
  glyph: string;
  title: string;
  blurb: string;
}

const EXCURSIONS: ExcursionEntry[] = [
  {
    href: "/chat",
    numeral: "II",
    glyph: "✦",
    title: "Discourse",
    blurb:
      "Interrogate the catalogue. The atlas answers in sentences; the LLM cites the stars by name.",
  },
  {
    href: "/graph",
    numeral: "III",
    glyph: "⚹",
    title: "Constellations",
    blurb:
      "Drift across the canvas. Complementary, alternative, and built-on relations render as drawn lines.",
  },
  {
    href: "/reports",
    numeral: "IV",
    glyph: "§",
    title: "Publications",
    blurb:
      "Commission a report — landscape, project ideas, tech stacks, or gap analysis — typeset in markdown.",
  },
];

export default function DashboardPage() {
  const [stats, setStats] = useState<AppStats | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getStats(), getHealth()])
      .then(([s, h]) => {
        setStats(s);
        setHealth(h);
      })
      .catch((err) => setError(err.message));
  }, []);

  const entries: StatEntry[] = [
    {
      numeral: "i.",
      label: "Repositories",
      value: stats?.total_repos,
      hint: "starred & indexed",
    },
    {
      numeral: "ii.",
      label: "Categories",
      value: stats?.categories_count,
      hint: "distinct domains",
    },
    {
      numeral: "iii.",
      label: "Constellation lines",
      value: stats?.relations_count,
      hint: "semantic edges",
    },
    {
      numeral: "iv.",
      label: "Hypotheses",
      value: stats?.ideas_count,
      hint: "project ideas drafted",
    },
  ];

  return (
    <div className="space-y-14">
      <PageHeader
        eyebrow="Folio § Observatory"
        folio="No. 01"
        title="Tonight's Catalogue"
        description="A standing record of the library: a starred-repo atlas continuously redrawn by language models, embeddings, and a stubbornly small set of opinions."
      />

      {error && (
        <div className="animate-fade-up rounded-sm border border-destructive/40 bg-destructive/5 px-5 py-4">
          <p className="eyebrow text-destructive">Connection error</p>
          <p className="mt-2 font-serif text-sm italic text-destructive/90">
            {error}. Confirm the backend is running on{" "}
            <code className="font-mono not-italic">localhost:8000</code>.
          </p>
        </div>
      )}

      {/* Statistics — editorial four-column layout */}
      <section className="animate-fade-up [animation-delay:120ms]">
        <p className="eyebrow text-muted-foreground">Standing Inventory</p>
        <div className="mt-5 grid grid-cols-2 gap-x-10 gap-y-10 md:grid-cols-4">
          {entries.map((e) => (
            <div key={e.label} className="relative">
              <p className="font-mono text-folio text-muted-foreground/70 tabular">
                {e.numeral}
              </p>
              <p className="mt-2 font-display text-[3.4rem] font-light italic leading-none text-foreground tabular">
                {e.value === undefined ? (
                  <span className="text-muted-foreground/40">—</span>
                ) : (
                  e.value.toLocaleString()
                )}
              </p>
              <p className="mt-4 font-serif text-[15px] tracking-tight text-foreground">
                {e.label}
              </p>
              <p className="mt-1 font-mono text-[11px] uppercase tracking-wider text-muted-foreground/70">
                {e.hint}
              </p>
            </div>
          ))}
        </div>
      </section>

      <div className="rule-line" />

      {/* Excursions — quick links rephrased as journey invitations */}
      <section className="animate-fade-up [animation-delay:200ms]">
        <div className="flex items-baseline justify-between">
          <p className="eyebrow text-muted-foreground">Excursions</p>
          <p className="font-mono text-folio text-muted-foreground/70">
            Three routes
          </p>
        </div>

        <div className="mt-6 grid gap-px overflow-hidden rounded-sm border border-border/70 bg-border/70 md:grid-cols-3">
          {EXCURSIONS.map((ex) => (
            <Link
              key={ex.href}
              href={ex.href}
              className="group relative flex flex-col gap-3 bg-background p-6 transition-colors hover:bg-muted/30"
            >
              <div className="flex items-baseline justify-between">
                <span className="font-mono text-folio text-muted-foreground/60">
                  {ex.numeral}
                </span>
                <span className="text-base text-amber" aria-hidden>
                  {ex.glyph}
                </span>
              </div>
              <h3 className="font-display text-2xl font-light italic leading-none text-foreground">
                {ex.title}
              </h3>
              <p className="font-serif text-[13px] leading-relaxed text-muted-foreground">
                {ex.blurb}
              </p>
              <span className="mt-2 inline-flex items-center gap-2 text-xs text-amber/80 transition-all group-hover:gap-3">
                <span className="eyebrow">Enter</span>
                <span aria-hidden>→</span>
              </span>
            </Link>
          ))}
        </div>
      </section>

      {/* System health — footer-style strip */}
      <section className="animate-fade-up [animation-delay:280ms]">
        <div className="flex items-baseline justify-between">
          <p className="eyebrow text-muted-foreground">Instruments</p>
          <p className="font-mono text-folio text-muted-foreground/70">
            Live telemetry
          </p>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-x-8 gap-y-3 border-t border-border/60 py-4">
          <HealthDot
            label="API"
            value={health?.status}
            okValue="ok"
          />
          <HealthDot label="Postgres" value={health?.db} okValue="ok" />
          <HealthDot label="Redis" value={health?.redis} okValue="ok" />
          <span className="ml-auto font-mono text-folio text-muted-foreground/60">
            polled · {new Date().toISOString().slice(11, 19)}Z
          </span>
        </div>
      </section>
    </div>
  );
}

function HealthDot({
  label,
  value,
  okValue,
}: {
  label: string;
  value?: string;
  okValue: string;
}) {
  const isOk = value === okValue;
  const isUnknown = value === undefined;
  const color = isUnknown
    ? "bg-muted-foreground/40"
    : isOk
      ? "bg-success"
      : "bg-destructive";
  return (
    <div className="flex items-center gap-2.5">
      <span className={`h-1.5 w-1.5 rounded-full ${color}`} aria-hidden />
      <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted-foreground">
        {label}
      </span>
      <span className="font-mono text-[11px] tabular text-foreground/80">
        {value ?? "unknown"}
      </span>
    </div>
  );
}
