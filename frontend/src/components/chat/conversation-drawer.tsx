"use client";

import { useEffect, useState } from "react";
import { listConversations, getConversation, deleteConversation } from "@/lib/api";
import { useChatStore } from "@/lib/stores/chat-store";
import type { ConversationSummary } from "@/types";

export function ConversationDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { loadConversation, conversationId } = useChatStore();
  const [items, setItems] = useState<ConversationSummary[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    listConversations()
      .then(setItems)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [open]);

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
    } catch (err) {
      console.error(err);
    }
  };

  if (!open) return null;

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

        <div className="flex-1 overflow-y-auto px-3 py-3">
          {loading ? (
            <p className="px-3 py-6 text-center font-mono text-folio text-muted-foreground/70">
              Loading…
            </p>
          ) : items.length === 0 ? (
            <p className="px-3 py-6 text-center font-serif text-[13px] italic text-muted-foreground">
              No past conversations yet.
            </p>
          ) : (
            <ul className="space-y-1">
              {items.map((c) => {
                const isActive = c.id === conversationId;
                return (
                  <li key={c.id} className="group relative">
                    <button
                      onClick={() => handleOpen(c.id)}
                      className={`w-full rounded-sm px-3 py-2.5 text-left transition-colors ${
                        isActive
                          ? "bg-amber/10"
                          : "hover:bg-muted/40"
                      }`}
                    >
                      <p className="line-clamp-2 font-serif text-[13px] leading-tight text-foreground">
                        {c.first_message || "Untitled thread"}
                      </p>
                      <div className="mt-1 flex items-baseline justify-between">
                        <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
                          {c.message_count} msg{c.message_count !== 1 ? "s" : ""}
                        </span>
                        <span className="font-mono text-[10px] tabular text-muted-foreground/50">
                          {c.id.slice(0, 8)}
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
          )}
        </div>
      </aside>
    </>
  );
}
