interface PageHeaderProps {
  title: string;
  description?: string;
  eyebrow?: string;
  folio?: string;
  actions?: React.ReactNode;
}

export function PageHeader({
  title,
  description,
  eyebrow,
  folio,
  actions,
}: PageHeaderProps) {
  return (
    <header className="animate-fade-up">
      <div className="flex items-baseline justify-between gap-6">
        <p className="eyebrow text-muted-foreground">
          {eyebrow ?? "Stargraph"}
        </p>
        {folio && (
          <p className="font-mono text-folio text-muted-foreground/70 tabular">
            {folio}
          </p>
        )}
      </div>

      <div className="mt-3 flex items-start justify-between gap-6">
        <div className="min-w-0 flex-1">
          <h1 className="font-display text-[2.6rem] font-light leading-[1.05] tracking-tight text-foreground">
            {title}
          </h1>
          {description && (
            <p className="mt-3 max-w-xl font-serif text-[15px] italic leading-relaxed text-muted-foreground">
              {description}
            </p>
          )}
        </div>
        {actions && (
          <div className="flex shrink-0 items-center gap-2 pt-2">{actions}</div>
        )}
      </div>

      <div className="mt-6 rule-line" />
    </header>
  );
}
