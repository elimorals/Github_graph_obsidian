"use client";

import { useEffect, useState, use } from "react";
import Link from "next/link";
import { PageHeader } from "@/components/shared/page-header";
import { getRepoDetail, getNeighbors, reprocessRepo } from "@/lib/api";
import { toast } from "@/lib/stores/toast-store";
import type { RepoDetail, NeighborResult } from "@/types";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default function RepoDetailPage({ params }: PageProps) {
  const { id } = use(params);
  const [repo, setRepo] = useState<RepoDetail | null>(null);
  const [neighbors, setNeighbors] = useState<NeighborResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [reprocessing, setReprocessing] = useState(false);

  const handleReprocess = async () => {
    setReprocessing(true);
    try {
      await reprocessRepo(id);
      toast.info(
        "Queued for reprocessing",
        "Profile and embeddings will refresh in the background.",
      );
    } catch (err) {
      toast.error(
        "Could not reprocess",
        err instanceof Error ? err.message : String(err),
      );
    } finally {
      setReprocessing(false);
    }
  };

  useEffect(() => {
    getRepoDetail(id)
      .then(setRepo)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [id]);

  useEffect(() => {
    if (!repo) return;
    getNeighbors(repo.id)
      .then(setNeighbors)
      .catch(() => setNeighbors(null));
  }, [repo]);

  if (loading) {
    return (
      <div className="flex h-[60vh] items-center justify-center">
        <p className="eyebrow text-muted-foreground/70">Compiling entry…</p>
      </div>
    );
  }

  if (!repo) {
    return (
      <div className="flex h-[60vh] flex-col items-center justify-center text-center">
        <p className="eyebrow text-muted-foreground/70">Not found</p>
        <p className="mt-3 font-serif text-[14px] italic text-muted-foreground">
          This entry is not in the catalogue.
        </p>
        <Link
          href="/repos"
          className="mt-6 font-mono text-[11px] uppercase tracking-[0.18em] text-amber transition-colors hover:underline"
        >
          ← Back to library
        </Link>
      </div>
    );
  }

  const [owner, name] = (repo.full_name || "").split("/");

  return (
    <div className="space-y-10">
      <PageHeader
        eyebrow={`Folio § Catalogue entry · ${repo.category ?? "Other"}`}
        folio={repo.id.slice(0, 8)}
        title={name || repo.full_name}
        description={
          owner ? `by ${owner}.` : `Detail record for ${repo.full_name}.`
        }
        actions={
          <div className="flex flex-wrap gap-2">
            <Link
              href="/repos"
              className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber"
            >
              ← Library
            </Link>
            <button
              onClick={handleReprocess}
              disabled={reprocessing}
              className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber disabled:opacity-40"
            >
              {reprocessing ? "Queuing…" : "Reprocess ↻"}
            </button>
            <a
              href={`https://github.com/${repo.full_name}`}
              target="_blank"
              rel="noopener noreferrer"
              className="rounded-sm border border-amber/60 bg-amber/10 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-amber transition-colors hover:bg-amber/20"
            >
              GitHub ↗
            </a>
          </div>
        }
      />

      <div className="grid gap-10 md:grid-cols-3">
        {/* Left: attributes + neighbors */}
        <aside className="space-y-8 md:col-span-1">
          <section>
            <p className="eyebrow text-muted-foreground/70">Attributes</p>
            <dl className="mt-4 space-y-2">
              <Row label="Stars" value={repo.stars.toLocaleString()} tabular />
              <Row label="Forks" value={repo.forks.toLocaleString()} tabular />
              <Row label="Language" value={repo.language ?? "—"} />
              <Row label="License" value={repo.license ?? "—"} />
              <Row label="Complexity" value={repo.complexity ?? "—"} />
              <Row label="Sync status" value={repo.sync_status} />
              <Row label="Relations" value={String(repo.relation_count)} tabular />
              {repo.starred_at && (
                <Row
                  label="Starred"
                  value={new Date(repo.starred_at).toISOString().slice(0, 10)}
                  tabular
                />
              )}
              {repo.pushed_at && (
                <Row
                  label="Pushed"
                  value={new Date(repo.pushed_at).toISOString().slice(0, 10)}
                  tabular
                />
              )}
              {repo.model_used && (
                <Row label="Profiled by" value={repo.model_used} />
              )}
            </dl>
          </section>

          {repo.categories.length > 0 && (
            <section>
              <p className="eyebrow text-muted-foreground/70">Categories</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {repo.categories.map((c) => (
                  <Chip key={c} accent="celestial">
                    {c}
                  </Chip>
                ))}
              </div>
            </section>
          )}

          {repo.topics.length > 0 && (
            <section>
              <p className="eyebrow text-muted-foreground/70">Topics</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {repo.topics.map((t) => (
                  <Chip key={t} accent="muted">
                    #{t}
                  </Chip>
                ))}
              </div>
            </section>
          )}

          {neighbors && neighbors.neighbors.length > 0 && (
            <section>
              <p className="eyebrow text-muted-foreground/70">Constellation</p>
              <ul className="mt-3 space-y-2.5">
                {neighbors.neighbors.slice(0, 10).map((n) => (
                  <li
                    key={n.repo.id}
                    className="border-l border-border/50 pl-3 transition-colors hover:border-amber"
                  >
                    <Link
                      href={`/repos/${n.repo.id}`}
                      className="block group"
                    >
                      <div className="flex items-baseline justify-between gap-2">
                        <p className="font-mono text-[11px] text-foreground/85 transition-colors group-hover:text-amber">
                          {n.repo.full_name}
                        </p>
                        <span className="shrink-0 font-mono text-[10px] tabular text-amber/80">
                          {(n.relation.strength * 100).toFixed(0)}%
                        </span>
                      </div>
                      <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.18em] text-celestial">
                        {n.relation.type.replace("_", " ")}
                      </p>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </aside>

        {/* Right: summary + capabilities + use cases */}
        <div className="space-y-8 md:col-span-2">
          {repo.summary && (
            <section>
              <p className="eyebrow text-muted-foreground/70">Summary</p>
              <p className="mt-3 font-serif text-[16px] italic leading-relaxed text-foreground/90">
                {repo.summary}
              </p>
            </section>
          )}

          {repo.description && (
            <section>
              <p className="eyebrow text-muted-foreground/70">Author's description</p>
              <p className="mt-3 font-serif text-[14px] leading-relaxed text-muted-foreground">
                {repo.description}
              </p>
            </section>
          )}

          {repo.technologies.length > 0 && (
            <SectionList
              title="Technologies"
              items={repo.technologies}
              renderItem={(t) => (
                <Chip key={t} accent="amber">
                  {t}
                </Chip>
              )}
            />
          )}

          {repo.capabilities.length > 0 && (
            <SectionList
              title="Capabilities"
              items={repo.capabilities}
              renderItem={(c) => (
                <li key={c} className="font-serif text-[14px] leading-relaxed">
                  <span className="text-amber/70 mr-2" aria-hidden>
                    ✦
                  </span>
                  {c}
                </li>
              )}
              as="ul"
            />
          )}

          {repo.integration_points.length > 0 && (
            <SectionList
              title="Integration points"
              items={repo.integration_points}
              renderItem={(p) => (
                <li key={p} className="font-serif text-[14px] leading-relaxed">
                  <span className="text-celestial mr-2" aria-hidden>
                    ↔
                  </span>
                  {p}
                </li>
              )}
              as="ul"
            />
          )}

          {repo.use_cases.length > 0 && (
            <SectionList
              title="Use cases"
              items={repo.use_cases}
              renderItem={(u) => (
                <li key={u} className="font-serif text-[14px] leading-relaxed">
                  <span className="text-success mr-2" aria-hidden>
                    §
                  </span>
                  {u}
                </li>
              )}
              as="ul"
            />
          )}
        </div>
      </div>
    </div>
  );
}

function Row({
  label,
  value,
  tabular,
}: {
  label: string;
  value: string;
  tabular?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-border/30 pb-2">
      <dt className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/70">
        {label}
      </dt>
      <dd
        className={`font-serif text-[13px] text-foreground ${
          tabular ? "tabular" : ""
        }`}
      >
        {value}
      </dd>
    </div>
  );
}

function Chip({
  children,
  accent,
}: {
  children: React.ReactNode;
  accent: "amber" | "celestial" | "muted";
}) {
  const cls = {
    amber: "border-amber/40 bg-amber/5 text-amber",
    celestial: "border-celestial/40 bg-celestial/5 text-celestial",
    muted: "border-border/60 bg-muted/30 text-muted-foreground",
  }[accent];
  return (
    <span
      className={`inline-block rounded-sm border px-2 py-0.5 font-mono text-[11px] ${cls}`}
    >
      {children}
    </span>
  );
}

function SectionList<T>({
  title,
  items,
  renderItem,
  as = "div",
}: {
  title: string;
  items: T[];
  renderItem: (item: T) => React.ReactNode;
  as?: "div" | "ul";
}) {
  const Wrapper = as as keyof JSX.IntrinsicElements;
  return (
    <section>
      <p className="eyebrow text-muted-foreground/70">{title}</p>
      <Wrapper className="mt-3 flex flex-wrap gap-1.5">
        {items.map((it) => renderItem(it))}
      </Wrapper>
    </section>
  );
}
