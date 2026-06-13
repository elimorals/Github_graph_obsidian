"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { ThemeToggle } from "./theme-toggle";

interface NavItem {
  href: string;
  label: string;
  glyph: string;
  numeral: string;
}

const navItems: NavItem[] = [
  { href: "/", label: "Observatory", glyph: "◯", numeral: "01" },
  { href: "/chat", label: "Discourse", glyph: "✦", numeral: "02" },
  { href: "/graph", label: "Constellations", glyph: "⚹", numeral: "03" },
  { href: "/repos", label: "Library", glyph: "✧", numeral: "04" },
  { href: "/reports", label: "Publications", glyph: "§", numeral: "05" },
  { href: "/sync", label: "Telemetry", glyph: "↻", numeral: "06" },
  { href: "/obsidian", label: "Vault", glyph: "◈", numeral: "07" },
];

export function Sidebar() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  // Close drawer when route changes.
  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  // Lock body scroll while drawer is open on mobile.
  useEffect(() => {
    if (open) {
      const prev = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = prev;
      };
    }
  }, [open]);

  const nav = (
    <nav className="mt-6 flex-1 px-3">
      <p className="px-3 pb-3 eyebrow text-muted-foreground/70">Sections</p>
      <ul className="space-y-px">
        {navItems.map((item) => {
          const isActive =
            item.href === "/"
              ? pathname === "/"
              : pathname.startsWith(item.href);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                className={cn(
                  "group relative flex items-center gap-4 rounded-sm px-3 py-2.5 transition-colors",
                  isActive
                    ? "bg-amber/10 text-foreground"
                    : "text-muted-foreground hover:bg-muted/40 hover:text-foreground",
                )}
              >
                <span
                  className={cn(
                    "font-mono text-[10px] tabular tracking-wider",
                    isActive ? "text-amber" : "text-muted-foreground/60",
                  )}
                >
                  {item.numeral}
                </span>
                <span
                  className={cn(
                    "text-base leading-none transition-transform",
                    isActive ? "text-amber" : "text-muted-foreground/50",
                    "group-hover:translate-x-[1px]",
                  )}
                  aria-hidden
                >
                  {item.glyph}
                </span>
                <span className="font-serif text-[15px] tracking-tight">
                  {item.label}
                </span>
                {isActive && (
                  <span className="absolute right-3 text-amber" aria-hidden>
                    ›
                  </span>
                )}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );

  const wordmark = (
    <div className="px-6 pt-8 pb-6">
      <Link href="/" className="block group">
        <p className="eyebrow text-muted-foreground">An atlas of</p>
        <h1 className="mt-1 font-display text-2xl font-light italic leading-none tracking-tight text-foreground">
          Star<span className="text-amber">·</span>graph
        </h1>
        <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground">
          Est. <span className="tabular">MMXXVI</span>
        </p>
      </Link>
    </div>
  );

  const footer = (
    <div className="space-y-3 border-t border-border/60 px-6 py-5">
      <div className="flex items-end justify-between">
        <div>
          <p className="eyebrow text-muted-foreground/60">Catalogue</p>
          <p className="mt-1 font-mono text-xs tabular text-muted-foreground">
            v0.1 · localhost
          </p>
        </div>
        <span className="star-dot" aria-hidden />
      </div>
      <ThemeToggle />
    </div>
  );

  return (
    <>
      {/* Mobile hamburger */}
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Open navigation"
        className="fixed left-4 top-4 z-40 inline-flex h-10 w-10 items-center justify-center rounded-sm border border-border/60 bg-background/80 backdrop-blur md:hidden"
      >
        <span className="font-mono text-base text-foreground" aria-hidden>
          ☰
        </span>
      </button>

      {/* Mobile backdrop */}
      {open && (
        <button
          type="button"
          aria-label="Close navigation"
          onClick={() => setOpen(false)}
          className="fixed inset-0 z-40 bg-background/70 backdrop-blur-sm md:hidden"
        />
      )}

      {/* Sidebar — drawer on mobile, fixed column on md+ */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-border/60 bg-background transition-transform duration-200 md:relative md:translate-x-0 md:shrink-0",
          open ? "translate-x-0" : "-translate-x-full md:translate-x-0",
        )}
      >
        <div className="flex h-full flex-col">
          <div className="flex items-start justify-between md:block">
            {wordmark}
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close navigation"
              className="mr-4 mt-8 inline-flex h-8 w-8 items-center justify-center rounded-sm border border-border/60 text-muted-foreground hover:text-amber md:hidden"
            >
              ✕
            </button>
          </div>
          <div className="rule-line mx-6" />
          {nav}
          {footer}
        </div>
      </aside>
    </>
  );
}
