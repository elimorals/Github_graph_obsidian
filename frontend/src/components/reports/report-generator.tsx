"use client";

import { useState } from "react";
import type { ReportType } from "@/types";

const REPORT_TYPES: {
  value: ReportType;
  numeral: string;
  label: string;
  description: string;
}[] = [
  {
    value: "full_landscape",
    numeral: "I",
    label: "Full landscape",
    description:
      "A comprehensive cartography of every starred repo, grouped by domain.",
  },
  {
    value: "project_ideas",
    numeral: "II",
    label: "Project ideas",
    description:
      "Concrete project proposals that combine complementary repos in non-obvious ways.",
  },
  {
    value: "tech_stack_combos",
    numeral: "III",
    label: "Tech stack combos",
    description:
      "Best technology stacks derivable from the catalogue, grouped by domain.",
  },
  {
    value: "gap_analysis",
    numeral: "IV",
    label: "Gap analysis",
    description:
      "Capabilities and tools that would round out the existing stack but are missing.",
  },
];

interface ReportGeneratorProps {
  onGenerate: (type: ReportType, focusAreas?: string[]) => void;
  isGenerating: boolean;
}

export function ReportGenerator({
  onGenerate,
  isGenerating,
}: ReportGeneratorProps) {
  const [type, setType] = useState<ReportType>("full_landscape");
  const [focusInput, setFocusInput] = useState("");

  const handleGenerate = () => {
    const areas = focusInput
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    onGenerate(type, areas.length > 0 ? areas : undefined);
  };

  return (
    <div className="space-y-6 rounded-sm border border-border/60 bg-card/40 p-5">
      <div>
        <p className="eyebrow text-muted-foreground/70">Commission</p>
        <h2 className="mt-2 font-display text-2xl font-light italic leading-none text-foreground">
          A new publication
        </h2>
      </div>

      <div className="rule-line" />

      {/* Type radio-as-list — more deliberate than a Select */}
      <fieldset>
        <legend className="eyebrow text-muted-foreground/70">Genre</legend>
        <ul className="mt-3 space-y-1">
          {REPORT_TYPES.map((rt) => (
            <li key={rt.value}>
              <label
                className={`flex cursor-pointer items-start gap-3 rounded-sm border border-transparent p-2.5 transition-colors ${
                  type === rt.value
                    ? "border-amber/40 bg-amber/5"
                    : "hover:bg-muted/30"
                }`}
              >
                <input
                  type="radio"
                  name="report-type"
                  value={rt.value}
                  checked={type === rt.value}
                  onChange={() => setType(rt.value)}
                  className="sr-only"
                />
                <span
                  className={`mt-0.5 font-mono text-folio tabular ${
                    type === rt.value ? "text-amber" : "text-muted-foreground/60"
                  }`}
                >
                  {rt.numeral}
                </span>
                <div className="min-w-0 flex-1">
                  <p
                    className={`font-serif text-[14px] tracking-tight ${
                      type === rt.value ? "text-foreground" : "text-foreground/85"
                    }`}
                  >
                    {rt.label}
                  </p>
                  <p className="mt-0.5 font-serif text-[12px] italic leading-relaxed text-muted-foreground">
                    {rt.description}
                  </p>
                </div>
              </label>
            </li>
          ))}
        </ul>
      </fieldset>

      <div>
        <label className="block">
          <span className="eyebrow text-muted-foreground/70">Focus areas</span>
          <input
            type="text"
            placeholder="AI/ML, Rust, Web Frameworks"
            value={focusInput}
            onChange={(e) => setFocusInput(e.target.value)}
            className="mt-2 block w-full border-0 border-b border-border/60 bg-transparent pb-1 font-mono text-[12px] tracking-wider text-foreground placeholder:text-muted-foreground/40 focus:border-amber focus:outline-none"
          />
        </label>
        <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
          comma-separated · optional
        </p>
      </div>

      <button
        onClick={handleGenerate}
        disabled={isGenerating}
        className="w-full rounded-sm border border-amber/60 bg-amber/10 py-2.5 font-mono text-[11px] uppercase tracking-[0.22em] text-amber transition-colors hover:bg-amber/20 disabled:opacity-40 disabled:hover:bg-amber/10"
      >
        {isGenerating ? "Composing…" : "Commission ▸"}
      </button>
    </div>
  );
}
