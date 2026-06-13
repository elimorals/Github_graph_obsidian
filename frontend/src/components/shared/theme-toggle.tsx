"use client";

import { useEffect, useState } from "react";

type Mode = "dark" | "light";

const STORAGE_KEY = "stargraph-theme";

function applyTheme(mode: Mode): void {
  const root = document.documentElement;
  if (mode === "light") {
    root.classList.add("light");
  } else {
    root.classList.remove("light");
  }
}

function readStoredMode(): Mode {
  if (typeof window === "undefined") return "dark";
  const stored = window.localStorage.getItem(STORAGE_KEY);
  if (stored === "light" || stored === "dark") return stored;
  return "dark";
}

export function ThemeToggle() {
  const [mode, setMode] = useState<Mode>("dark");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    const initial = readStoredMode();
    setMode(initial);
    applyTheme(initial);
    setMounted(true);
  }, []);

  const toggle = () => {
    const next: Mode = mode === "dark" ? "light" : "dark";
    setMode(next);
    applyTheme(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // ignore quota / disabled storage
    }
  };

  if (!mounted) return null;

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={`Switch to ${mode === "dark" ? "light" : "dark"} mode`}
      className="inline-flex items-center gap-2 rounded-sm border border-border/60 px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber"
    >
      <span aria-hidden>{mode === "dark" ? "☾" : "☀"}</span>
      <span>{mode === "dark" ? "Day" : "Night"}</span>
    </button>
  );
}
