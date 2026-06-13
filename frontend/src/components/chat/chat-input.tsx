"use client";

import { useState, useRef, type KeyboardEvent } from "react";
import { Textarea } from "@/components/ui/textarea";

interface ChatInputProps {
  onSend: (message: string) => void;
  disabled?: boolean;
}

export function ChatInput({ onSend, disabled }: ChatInputProps) {
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSend = () => {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setValue("");
    textareaRef.current?.focus();
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const canSend = !disabled && value.trim().length > 0;

  return (
    <div className="group relative">
      <div className="flex items-start gap-3 border-t border-border/60 pt-4">
        <span
          className="mt-2 font-display text-xl italic leading-none text-celestial"
          aria-hidden
        >
          Q.
        </span>
        <Textarea
          ref={textareaRef}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Pose your question to the atlas…"
          disabled={disabled}
          rows={1}
          className="flex-1 min-h-[44px] max-h-[140px] resize-none border-0 bg-transparent px-0 font-mono text-[13px] uppercase tracking-[0.06em] placeholder:font-serif placeholder:text-[14px] placeholder:normal-case placeholder:italic placeholder:tracking-normal placeholder:text-muted-foreground/60 focus-visible:ring-0 focus-visible:ring-offset-0"
        />
        <button
          onClick={handleSend}
          disabled={!canSend}
          className={`shrink-0 self-end rounded-sm border px-4 py-2 font-mono text-[11px] uppercase tracking-[0.18em] transition-all ${
            canSend
              ? "border-amber/60 bg-amber/10 text-amber hover:bg-amber/20"
              : "border-border/40 text-muted-foreground/40"
          }`}
        >
          Send <span className="ml-1.5">↵</span>
        </button>
      </div>
      <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/50">
        ⏎ to send · ⇧⏎ for a new line
      </p>
    </div>
  );
}
