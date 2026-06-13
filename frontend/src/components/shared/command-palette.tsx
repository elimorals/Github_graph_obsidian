"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { listRepos } from "@/lib/api";
import type { RepoListItem } from "@/types";

type Action =
  | { kind: "page"; label: string; href: string; hint?: string }
  | { kind: "repo"; label: string; href: string; hint?: string; id: string };

const PAGES: Action[] = [
  { kind: "page", label: "Observatory", href: "/", hint: "Dashboard" },
  { kind: "page", label: "Discourse", href: "/chat", hint: "Chat" },
  { kind: "page", label: "Constellations", href: "/graph", hint: "Graph" },
  { kind: "page", label: "Library", href: "/repos", hint: "Catalogue" },
  { kind: "page", label: "Publications", href: "/reports", hint: "Reports" },
  { kind: "page", label: "Telemetry", href: "/sync", hint: "Sync" },
  { kind: "page", label: "Vault", href: "/obsidian", hint: "Obsidian" },
];

export function CommandPalette() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<RepoListItem[]>([]);
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  // Global hotkey
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const isMod = e.metaKey || e.ctrlKey;
      if (isMod && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((o) => !o);
      }
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  // Focus input on open
  useEffect(() => {
    if (open) {
      setActiveIndex(0);
      setTimeout(() => inputRef.current?.focus(), 30);
    } else {
      setQuery("");
      setResults([]);
    }
  }, [open]);

  // Lock body scroll when open
  useEffect(() => {
    if (open) {
      const prev = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = prev;
      };
    }
  }, [open]);

  // Debounced repo search
  useEffect(() => {
    if (!open || query.trim().length < 2) {
      setResults([]);
      return;
    }
    const handle = setTimeout(() => {
      listRepos({ search: query.trim(), limit: 6 })
        .then((d) => setResults(d.items))
        .catch(() => setResults([]));
    }, 200);
    return () => clearTimeout(handle);
  }, [query, open]);

  const filteredPages = PAGES.filter(
    (p) =>
      !query ||
      p.label.toLowerCase().includes(query.toLowerCase()) ||
      (p.hint || "").toLowerCase().includes(query.toLowerCase()),
  );

  const repoActions: Action[] = results.map((r) => ({
    kind: "repo",
    label: r.full_name,
    href: `/repos/${r.id}`,
    hint: r.category ?? r.language ?? undefined,
    id: r.id,
  }));

  const allActions: Action[] = [...filteredPages, ...repoActions];

  const handleSelect = useCallback(
    (action: Action) => {
      setOpen(false);
      router.push(action.href);
    },
    [router],
  );

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((i) => Math.min(allActions.length - 1, i + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((i) => Math.max(0, i - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const action = allActions[activeIndex];
      if (action) handleSelect(action);
    }
  };

  if (!open) return null;

  return (
    <>
      <button
        type="button"
        aria-label="Close palette"
        onClick={() => setOpen(false)}
        className="fixed inset-0 z-[60] bg-background/70 backdrop-blur-sm"
      />
      <div className="fixed inset-x-0 top-[10vh] z-[70] flex justify-center px-4 animate-fade-up">
        <div className="w-full max-w-xl overflow-hidden rounded-sm border border-amber/40 bg-card shadow-2xl">
          <div className="flex items-center gap-3 border-b border-border/60 px-5 py-3">
            <span
              className="font-display text-xl italic leading-none text-amber"
              aria-hidden
            >
              ⌕
            </span>
            <input
              ref={inputRef}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setActiveIndex(0);
              }}
              onKeyDown={handleKeyDown}
              placeholder="Jump to a section or search repos…"
              className="flex-1 border-0 bg-transparent font-mono text-[13px] tracking-wider text-foreground placeholder:font-serif placeholder:text-[14px] placeholder:normal-case placeholder:italic placeholder:tracking-normal placeholder:text-muted-foreground/60 focus:outline-none"
            />
            <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
              ⌘K
            </span>
          </div>

          <div className="max-h-[60vh] overflow-y-auto px-2 py-2">
            {allActions.length === 0 ? (
              <p className="px-4 py-6 text-center font-serif text-[13px] italic text-muted-foreground">
                No matches.
              </p>
            ) : (
              <ul>
                {filteredPages.length > 0 && (
                  <>
                    <li className="px-3 pt-2 pb-1 eyebrow text-muted-foreground/60">
                      Sections
                    </li>
                    {filteredPages.map((p, i) => (
                      <ActionRow
                        key={p.href}
                        action={p}
                        active={i === activeIndex}
                        onClick={() => handleSelect(p)}
                      />
                    ))}
                  </>
                )}

                {repoActions.length > 0 && (
                  <>
                    <li className="px-3 pt-3 pb-1 eyebrow text-muted-foreground/60">
                      Library
                    </li>
                    {repoActions.map((r, i) => (
                      <ActionRow
                        key={r.href}
                        action={r}
                        active={filteredPages.length + i === activeIndex}
                        onClick={() => handleSelect(r)}
                      />
                    ))}
                  </>
                )}
              </ul>
            )}
          </div>

          <div className="flex items-center justify-between border-t border-border/60 px-5 py-2 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
            <span>↑↓ navigate · ↵ open · esc close</span>
            <span className="tabular">{allActions.length} items</span>
          </div>
        </div>
      </div>
    </>
  );
}

function ActionRow({
  action,
  active,
  onClick,
}: {
  action: Action;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <li>
      <button
        onClick={onClick}
        className={`flex w-full items-baseline gap-3 rounded-sm px-3 py-2 text-left transition-colors ${
          active ? "bg-amber/10" : "hover:bg-muted/40"
        }`}
      >
        <span
          className={`font-mono text-[10px] uppercase tracking-[0.18em] ${
            active ? "text-amber" : "text-muted-foreground/60"
          }`}
        >
          {action.kind === "page" ? "Page" : "Repo"}
        </span>
        <span className="flex-1 truncate font-serif text-[14px] text-foreground">
          {action.label}
        </span>
        {action.hint && (
          <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
            {action.hint}
          </span>
        )}
      </button>
    </li>
  );
}
