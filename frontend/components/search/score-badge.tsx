import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// Score is 1 - cosine_distance (see chroma_vector_search_service.py), so
// effectively 0-1 with higher meaning more relevant. Bands are a heuristic,
// not a hard guarantee from the backend. Never destructive/red — low
// relevance isn't an error, just a weaker match.
function tone(score: number) {
  if (score >= 0.7) return "border-success/30 bg-success/10 text-success";
  if (score >= 0.45) return "border-warning/30 bg-warning/10 text-warning";
  return "border-border bg-muted text-muted-foreground";
}

export function ScoreBadge({ score }: { score: number }) {
  return (
    <Badge variant="outline" className={cn("shrink-0 font-mono", tone(score))}>
      {score.toFixed(3)}
    </Badge>
  );
}
