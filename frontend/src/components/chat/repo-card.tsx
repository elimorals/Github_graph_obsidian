import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";

interface RepoCardProps {
  fullName: string;
  summary?: string;
  language?: string | null;
  stars?: number;
  categories?: string[];
}

export function RepoCard({
  fullName,
  summary,
  language,
  stars,
  categories,
}: RepoCardProps) {
  return (
    <Card className="my-2 transition-colors hover:bg-muted/50">
      <CardContent className="p-3">
        <a
          href={`https://github.com/${fullName}`}
          target="_blank"
          rel="noopener noreferrer"
          className="font-mono text-sm font-medium text-primary hover:underline"
        >
          {fullName}
        </a>
        {summary && (
          <p className="mt-1 text-xs text-muted-foreground">{summary}</p>
        )}
        <div className="mt-2 flex flex-wrap gap-1">
          {language && <Badge variant="outline">{language}</Badge>}
          {stars !== undefined && (
            <Badge variant="secondary">{stars.toLocaleString()} stars</Badge>
          )}
          {categories?.map((cat) => (
            <Badge key={cat} variant="secondary">
              {cat}
            </Badge>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
