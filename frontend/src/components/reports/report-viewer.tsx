"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";

interface ReportViewerProps {
  content: string;
  title?: string;
}

export function ReportViewer({ content, title }: ReportViewerProps) {
  if (!content) {
    return (
      <div className="flex h-64 items-center justify-center rounded-sm border border-dashed border-border/50">
        <p className="font-serif text-[14px] italic text-muted-foreground">
          No content to display.
        </p>
      </div>
    );
  }

  return (
    <article className="rounded-sm border border-border/60 bg-card/30 px-8 py-10 sm:px-10 sm:py-12">
      {title && (
        <header className="mb-8">
          <p className="eyebrow text-muted-foreground/70">Publication</p>
          <h1 className="mt-3 font-display text-3xl font-light italic leading-tight text-foreground">
            {title}
          </h1>
          <div className="mt-5 rule-line" />
        </header>
      )}
      <div className="prose-celestial">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          rehypePlugins={[rehypeHighlight]}
        >
          {content}
        </ReactMarkdown>
      </div>
    </article>
  );
}
