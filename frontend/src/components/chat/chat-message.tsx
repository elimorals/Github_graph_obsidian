import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";
import type { ChatMessage as ChatMessageType } from "@/types";

interface ChatMessageProps {
  message: ChatMessageType;
}

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === "user";

  return (
    <article className="grid grid-cols-[auto_1fr] gap-x-5 animate-fade-up">
      <div className="flex flex-col items-end pt-1">
        <span
          className={`font-display text-2xl italic leading-none ${
            isUser ? "text-celestial" : "text-amber"
          }`}
        >
          {isUser ? "Q." : "A."}
        </span>
        <span className="mt-1 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground/60">
          {isUser ? "you" : "atlas"}
        </span>
      </div>

      <div className="min-w-0 pb-2">
        {isUser ? (
          <p className="font-mono text-[13px] uppercase tracking-[0.06em] leading-relaxed text-foreground">
            {message.content}
          </p>
        ) : (
          <div className="prose-celestial text-[15px]">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              rehypePlugins={[rehypeHighlight]}
            >
              {message.content || "…"}
            </ReactMarkdown>
          </div>
        )}
      </div>
    </article>
  );
}
