"use client";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useGraphStore } from "@/lib/stores/graph-store";

interface GraphControlsProps {
  categories: string[];
  languages: string[];
  onRefresh: () => void;
}

export function GraphControls({
  categories,
  languages,
  onRefresh,
}: GraphControlsProps) {
  const { filters, setFilters } = useGraphStore();

  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3 border-y border-border/60 py-3">
      <Field label="Category">
        <Select
          value={filters.category || "_all"}
          onValueChange={(v) =>
            setFilters({ category: v === "_all" ? undefined : v })
          }
        >
          <SelectTrigger className="h-8 w-[180px] border-0 border-b border-border/60 bg-transparent px-0 font-mono text-[12px] uppercase tracking-wider rounded-none focus:ring-0">
            <SelectValue placeholder="All" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="_all">All categories</SelectItem>
            {categories.map((cat) => (
              <SelectItem key={cat} value={cat}>
                {cat}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>

      <Field label="Language">
        <Select
          value={filters.language || "_all"}
          onValueChange={(v) =>
            setFilters({ language: v === "_all" ? undefined : v })
          }
        >
          <SelectTrigger className="h-8 w-[160px] border-0 border-b border-border/60 bg-transparent px-0 font-mono text-[12px] uppercase tracking-wider rounded-none focus:ring-0">
            <SelectValue placeholder="All" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="_all">All languages</SelectItem>
            {languages.map((lang) => (
              <SelectItem key={lang} value={lang}>
                {lang}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>

      <Field label="Min strength">
        <input
          type="number"
          min={0}
          max={1}
          step={0.05}
          value={filters.min_strength}
          onChange={(e) =>
            setFilters({ min_strength: parseFloat(e.target.value) || 0 })
          }
          className="h-8 w-[64px] border-0 border-b border-border/60 bg-transparent px-0 font-mono text-[12px] tabular tracking-wider text-foreground focus:outline-none focus:border-amber"
        />
      </Field>

      <button
        onClick={onRefresh}
        className="ml-auto rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber"
      >
        Redraw ↻
      </button>
    </div>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
        {label}
      </span>
      {children}
    </label>
  );
}
