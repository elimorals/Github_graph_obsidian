"use client";

import { useRef, useEffect, useState } from "react";
import { PageHeader } from "@/components/shared/page-header";
import { ChatInput } from "@/components/chat/chat-input";
import { ChatMessage } from "@/components/chat/chat-message";
import { ConversationDrawer } from "@/components/chat/conversation-drawer";
import { useChatStore } from "@/lib/stores/chat-store";
import { streamChat } from "@/lib/api";

const PROMPTS = [
  "Which ML serving frameworks have I starred?",
  "Suggest a side project combining my Web and AI repos.",
  "What gaps exist in my data engineering stack?",
];

export default function ChatPage() {
  const {
    messages,
    conversationId,
    isStreaming,
    useRerank,
    addUserMessage,
    startAssistantMessage,
    appendToAssistant,
    setStreaming,
    setConversationId,
    setUseRerank,
    clearChat,
  } = useChatStore();

  const scrollRef = useRef<HTMLDivElement>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  const handleSend = (message: string) => {
    addUserMessage(message);
    setStreaming(true);

    const assistantId = startAssistantMessage();

    const { startStream } = streamChat(
      message,
      conversationId ?? undefined,
      useRerank,
    );
    startStream(
      (chunk) => appendToAssistant(assistantId, chunk),
      (convId) => {
        setConversationId(convId);
        setStreaming(false);
      },
      (error) => {
        appendToAssistant(assistantId, `\n\nError: ${error.message}`);
        setStreaming(false);
      },
    );
  };

  return (
    <div className="flex h-[calc(100vh-5rem)] flex-col gap-8">
      <PageHeader
        eyebrow="Folio § Discourse"
        folio="No. 02"
        title="A conversation with the atlas"
        description="The catalogue holds a vocabulary — categories, technologies, capabilities. Ask in plain prose; receive cited prose in return."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <label
              title="When on, candidate repos are re-ranked by Claude Haiku before generating the answer. Turn off if responses feel off."
              className="flex items-center gap-2 rounded-sm border border-border/60 px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground"
            >
              <input
                type="checkbox"
                checked={useRerank}
                onChange={(e) => setUseRerank(e.target.checked)}
                className="h-3 w-3 accent-amber"
              />
              <span>Re-rank</span>
            </label>
            <button
              onClick={() => setDrawerOpen(true)}
              className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber"
            >
              Past threads
            </button>
            {messages.length > 0 && (
              <button
                onClick={clearChat}
                className="rounded-sm border border-border/60 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:border-amber/40 hover:text-amber"
              >
                New thread
              </button>
            )}
          </div>
        }
      />

      <div
        ref={scrollRef}
        className="flex-1 space-y-10 overflow-y-auto pr-2"
      >
        {messages.length === 0 && (
          <div className="flex h-full flex-col items-start justify-center">
            <p className="eyebrow text-muted-foreground/70">An invitation</p>
            <p className="mt-4 font-display text-3xl font-light italic leading-tight text-foreground/85">
              What would you ask <br />
              of your starred library?
            </p>
            <div className="mt-10 space-y-2">
              <p className="eyebrow text-muted-foreground/70">Examples</p>
              <ul className="mt-3 space-y-1.5">
                {PROMPTS.map((p) => (
                  <li
                    key={p}
                    className="cursor-pointer font-serif text-[14px] italic leading-relaxed text-muted-foreground transition-colors hover:text-amber"
                    onClick={() => handleSend(p)}
                  >
                    <span className="text-amber/60 mr-3" aria-hidden>
                      ✦
                    </span>
                    {p}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {messages.map((msg) => (
          <ChatMessage key={msg.id} message={msg} />
        ))}

        {isStreaming &&
          messages.at(-1)?.role === "assistant" &&
          !messages.at(-1)?.content && (
            <div className="flex items-center gap-2 pl-12">
              <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
                consulting
              </span>
              <span className="flex gap-0.5">
                <span
                  className="h-1 w-1 rounded-full bg-amber/70 animate-ellipsis-pulse"
                  style={{ animationDelay: "0ms" }}
                />
                <span
                  className="h-1 w-1 rounded-full bg-amber/70 animate-ellipsis-pulse"
                  style={{ animationDelay: "160ms" }}
                />
                <span
                  className="h-1 w-1 rounded-full bg-amber/70 animate-ellipsis-pulse"
                  style={{ animationDelay: "320ms" }}
                />
              </span>
            </div>
          )}
      </div>

      <ChatInput onSend={handleSend} disabled={isStreaming} />

      <ConversationDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
      />
    </div>
  );
}
