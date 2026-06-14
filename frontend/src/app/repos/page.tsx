"use client";

import { useEffect, useState, useCallback, useMemo } from "react";
import Link from "next/link";
import { PageHeader } from "@/components/shared/page-header";
import { listRepos, exportCatalogue } from "@/lib/api";
import { toast } from "@/lib/stores/toast-store";
import type { RepoListItem, ReposListFilters } from "@/types";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

const PAGE_SIZE = 25;

const SORT_OPTIONS: { value: ReposListFilters["sort"]; label: string }[] = [
  { value: "stars", label: "Most stars" },
  { value: "starred", label: "Recently starred" },
  { value: "recent", label: "Recently pushed" },
  { value: "name", label: "By name" },
];

export default function ReposPage() {
  const [items, setItems] = useState<RepoListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [language, setLanguage] = useState<string>("");
  const [category, setCategory] = useState<string>("");
  const [syncStatus, setSyncStatus] =
    useState<ReposListFilters["sync_status"] | "">("");
  const [sort, setSort] = useState<ReposListFilters["sort"]>("stars");
  const [offset, setOffset] = useState(0);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await listRepos({
        search: search || undefined,
        language: language || undefined,
        category: category || undefined,
        sync_status: syncStatus || undefined,
        sort,
        order: "desc",
        limit: PAGE_SIZE,
        offset,
      });
      setItems(data.items);
      setTotal(data.total);
    } catch (err) {
      console.error("Failed to load repos:", err);
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, [search, language, category, syncStatus, sort, offset]);

  useEffect(() => {
    load();
  }, [load]);

  const onSubmitSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setOffset(0);
    setSearch(searchInput.trim());
  };

  const onReset = () => {
    setSearchInput("");
    setSearch("");
    setLanguage("");
    setCategory("");
    setSyncStatus("");
    setSort("stars");
    setOffset(0);
  };

  const handleExport = async (format: "csv" | "json") => {
    try {
      const blob = await exportCatalogue(format, {
        search: search || undefined,
        category: category || undefined,
        language: language || undefined,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `stargraph-catalogue.${format}`;
      document.body.appendChild(a);
      a.click();
      URL.revokeObjectURL(url);
      document.body.removeChild(a);
      toast.success("Export ready", `${format.toUpperCase()} downloaded.`);
    } catch (err) {
      toast.error(
        "Export failed",
        err instanceof Error ? err.message : String(err),
      );
    }
  };

  const languages = useMemo(
    () =>
      [...new Set(items.map((i) => i.language).filter(Boolean) as string[])].sort(),
    [items],
  );

  const categories = useMemo(
    () =>
      [
        ...new Set(items.map((i) => i.category).filter(Boolean) as string[]),
      ].sort(),
    [items],
  );

  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-10">
      <PageHeader
        eyebrow="Folio § Library"
        folio="No. 06"
        title="The flat catalogue"
        description={`${total.toLocaleString()} entries on record. Search by name, summary, or topic; refine by language, category, status, or sort.`}
        actions={
          <DropdownMenu>
            <DropdownMenuTrigger className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber">
              Export ↓
            </DropdownMenuTrigger>
            <DropdownMenuContent
              align="end"
              className="font-mono text-[11px] uppercase tracking-[0.12em]"
            >
              <DropdownMenuItem onClick={() => handleExport("csv")}>
                CSV · spreadsheet
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => handleExport("json")}>
                JSON · array
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        }
      />

      {/* Search + filters */}
      <div className="space-y-4 border-y border-border/60 py-4">
        <form onSubmit={onSubmitSearch} className="flex items-center gap-3">
          <span
            className="font-display text-xl italic leading-none text-celestial"
            aria-hidden
          >
            ⌕
          </span>
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search by name, summary, or description…"
            className="flex-1 border-0 border-b border-border/60 bg-transparent pb-1 font-mono text-[13px] tracking-wider text-foreground placeholder:font-serif placeholder:text-[14px] placeholder:normal-case placeholder:italic placeholder:text-muted-foreground/60 focus:border-amber focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-sm border border-amber/60 bg-amber/10 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-amber transition-colors hover:bg-amber/20"
          >
            Search ↵
          </button>
          {(search || language || category || sort !== "stars") && (
            <button
              type="button"
              onClick={onReset}
              className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:text-amber"
            >
              Reset
            </button>
          )}
        </form>

        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <Filter
            label="Language"
            value={language}
            onChange={(v) => {
              setLanguage(v);
              setOffset(0);
            }}
            options={languages}
          />
          <Filter
            label="Category"
            value={category}
            onChange={(v) => {
              setCategory(v);
              setOffset(0);
            }}
            options={categories}
          />
          <label className="flex items-center gap-2">
            <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
              Status
            </span>
            <select
              value={syncStatus}
              onChange={(e) => {
                setSyncStatus(
                  (e.target.value || "") as ReposListFilters["sync_status"] | "",
                );
                setOffset(0);
              }}
              className="border-0 border-b border-border/60 bg-transparent pb-0.5 pr-2 font-mono text-[12px] uppercase tracking-wider text-foreground focus:border-amber focus:outline-none"
            >
              <option value="" className="bg-card">
                All
              </option>
              <option value="pending" className="bg-card">
                Pending
              </option>
              <option value="done" className="bg-card">
                Done
              </option>
              <option value="error" className="bg-card">
                Error
              </option>
            </select>
          </label>

          <label className="flex items-center gap-2">
            <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
              Sort
            </span>
            <select
              value={sort}
              onChange={(e) => {
                setSort(e.target.value as ReposListFilters["sort"]);
                setOffset(0);
              }}
              className="border-0 border-b border-border/60 bg-transparent pb-0.5 pr-2 font-mono text-[12px] uppercase tracking-wider text-foreground focus:border-amber focus:outline-none"
            >
              {SORT_OPTIONS.map((s) => (
                <option key={s.value} value={s.value} className="bg-card">
                  {s.label}
                </option>
              ))}
            </select>
          </label>

          <span className="ml-auto font-mono text-folio text-muted-foreground/70 tabular">
            page {page} / {totalPages}
          </span>
        </div>
      </div>

      {/* Results */}
      {loading ? (
        <p className="font-serif italic text-muted-foreground">Compiling…</p>
      ) : items.length === 0 ? (
        <div className="rounded-sm border border-dashed border-border/50 px-6 py-16 text-center">
          <p className="eyebrow text-muted-foreground/70">Empty record</p>
          <p className="mt-3 font-serif text-[14px] italic text-muted-foreground">
            No repositories match those filters.
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-border/40">
          {items.map((repo, i) => (
            <li key={repo.id}>
              <Link
                href={`/repos/${repo.id}`}
                className="group grid grid-cols-[auto_1fr_auto] items-baseline gap-4 py-4 transition-colors hover:bg-muted/20"
              >
                <span className="w-10 shrink-0 font-mono text-folio tabular text-muted-foreground/50">
                  {String(offset + i + 1).padStart(3, "0")}
                </span>
                <div className="min-w-0">
                  <div className="flex items-baseline gap-3">
                    <p className="font-mono text-[13px] tracking-tight text-foreground transition-colors group-hover:text-amber">
                      {repo.full_name}
                    </p>
                    {repo.language && (
                      <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
                        {repo.language}
                      </span>
                    )}
                    {repo.category && (
                      <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-celestial/80">
                        {repo.category}
                      </span>
                    )}
                  </div>
                  {(repo.summary || repo.description) && (
                    <p className="mt-1 max-w-3xl truncate font-serif text-[13px] italic text-muted-foreground">
                      {repo.summary || repo.description}
                    </p>
                  )}
                </div>
                <div className="text-right">
                  <p className="font-display text-xl font-light italic tabular leading-none text-amber/85">
                    {repo.stars.toLocaleString()}
                  </p>
                  <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
                    stars
                  </p>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between border-t border-border/60 pt-4">
          <button
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            disabled={offset === 0}
            className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber disabled:opacity-30 disabled:hover:border-border/60 disabled:hover:text-muted-foreground"
          >
            ← Previous
          </button>
          <span className="font-mono text-folio tabular text-muted-foreground">
            {(offset + 1).toLocaleString()} – {Math.min(offset + PAGE_SIZE, total).toLocaleString()} of {total.toLocaleString()}
          </span>
          <button
            onClick={() => setOffset(offset + PAGE_SIZE)}
            disabled={offset + PAGE_SIZE >= total}
            className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber disabled:opacity-30 disabled:hover:border-border/60 disabled:hover:text-muted-foreground"
          >
            Next →
          </button>
        </div>
      )}
    </div>
  );
}

function Filter({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: string[];
}) {
  return (
    <label className="flex items-center gap-2">
      <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
        {label}
      </span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="border-0 border-b border-border/60 bg-transparent pb-0.5 pr-2 font-mono text-[12px] uppercase tracking-wider text-foreground focus:border-amber focus:outline-none"
      >
        <option value="" className="bg-card">
          All
        </option>
        {options.map((o) => (
          <option key={o} value={o} className="bg-card">
            {o}
          </option>
        ))}
      </select>
    </label>
  );
}
