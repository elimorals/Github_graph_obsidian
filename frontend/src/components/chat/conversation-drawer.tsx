"use client";

import { useEffect, useState, useCallback } from "react";
import {
  listConversations,
  getConversation,
  deleteConversation,
} from "@/lib/api";
import { useChatStore } from "@/lib/stores/chat-store";
import type { ConversationSummary } from "@/types";

const PAGE = 30;

export function ConversationDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { loadConversation, conversationId } = useChatStore();
  const [items, setItems] = useState<ConversationSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [loading, setLoading] = useState(false);

  const load = useCallback(
    async (reset: boolean) => {
      setLoading(true);
      try {
        const res = await listConversations({
          search: search || undefined,
          limit: PAGE,
          offset: reset ? 0 : offset,
        });
        if (reset) {
          setItems(res.items);
        } else {
          setItems((prev) => [...prev, ...res.items]);
        }
        setTotal(res.total);
        if (reset) setOffset(res.items.length);
        else setOffset((o) => o + res.items.length);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    },
    [search, offset],
  );

  useEffect(() => {
    if (!open) return;
    setItems([]);
    setOffset(0);
    load(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, search]);

  const onSubmitSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setSearch(searchInput.trim());
  };

  const handleOpen = async (id: string) => {
    try {
      const detail = await getConversation(id);
      loadConversation(id, detail.messages);
      onClose();
    } catch (err) {
      console.error(err);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await deleteConversation(id);
      setItems((s) => s.filter((c) => c.id !== id));
      setTotal((t) => Math.max(0, t - 1));
    } catch (err) {
      console.error(err);
    }
  };

  if (!open) return null;

  const hasMore = items.length < total;

  return (
    <>
      <button
        type="button"
        aria-label="Close history"
        onClick={onClose}
        className="fixed inset-0 z-40 bg-background/70 backdrop-blur-sm"
      />
      <aside className="fixed inset-y-0 right-0 z-50 flex w-80 flex-col border-l border-border/60 bg-background animate-fade-up">
        <div className="flex items-center justify-between border-b border-border/60 px-5 py-4">
          <p className="eyebrow text-muted-foreground">Past threads</p>
          <button
            onClick={onClose}
            className="font-mono text-[11px] text-muted-foreground transition-colors hover:text-amber"
          >
            ✕
          </button>
        </div>

        <form onSubmit={onSubmitSearch} className="border-b border-border/60 px-5 py-3">
          <div className="flex items-center gap-2">
            <span className="font-display text-base italic leading-none text-celestial" aria-hidden>
              ⌕
            </span>
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search threads…"
              className="flex-1 border-0 border-b border-border/60 bg-transparent pb-1 font-mono text-[12px] text-foreground placeholder:font-serif placeholder:text-[13px] placeholder:italic placeholder:text-muted-foreground/60 focus:border-amber focus:outline-none"
            />
            {search && (
              <button
                type="button"
                onClick={() => {
                  setSearchInput("");
                  setSearch("");
                }}
                className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground hover:text-amber"
              >
                Reset
              </button>
            )}
          </div>
        </form>

        <div className="flex-1 overflow-y-auto px-3 py-3">
          {loading && items.length === 0 ? (
            <p className="px-3 py-6 text-center font-mono text-folio text-muted-foreground/70">
              Loading…
            </p>
          ) : items.length === 0 ? (
            <p className="px-3 py-6 text-center font-serif text-[13px] italic text-muted-foreground">
              {search ? "No matches." : "No past conversations yet."}
            </p>
          ) : (
            <>
              <ul className="space-y-1">
                {items.map((c) => {
                  const isActive = c.id === conversationId;
                  return (
                    <li key={c.id} className="group relative">
                      <button
                        onClick={() => handleOpen(c.id)}
                        className={`w-full rounded-sm px-3 py-2.5 text-left transition-colors ${
                          isActive ? "bg-amber/10" : "hover:bg-muted/40"
                        }`}
                      >
                        <p className="line-clamp-2 font-serif text-[13px] leading-tight text-foreground">
                          {c.title || c.first_message || "Untitled thread"}
                        </p>
                        <div className="mt-1 flex items-baseline justify-between">
                          <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
                            {c.message_count} msg{c.message_count !== 1 ? "s" : ""}
                          </span>
                          <span className="font-mono text-[10px] tabular text-muted-foreground/50">
                            {c.last_message_at
                              ? new Date(c.last_message_at).toISOString().slice(0, 10)
                              : c.id.slice(0, 8)}
                          </span>
                        </div>
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDelete(c.id);
                        }}
                        aria-label="Delete thread"
                        className="absolute right-2 top-2 hidden font-mono text-[10px] text-muted-foreground transition-colors hover:text-destructive group-hover:block"
                      >
                        ✕
                      </button>
                    </li>
                  );
                })}
              </ul>
              {hasMore && (
                <button
                  onClick={() => load(false)}
                  disabled={loading}
                  className="mt-4 w-full rounded-sm border border-border/60 py-2 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber disabled:opacity-40"
                >
                  {loading ? "Loading…" : `Load more (${total - items.length} left)`}
                </button>
              )}
            </>
          )}
        </div>
      </aside>
    </>
  );
}
