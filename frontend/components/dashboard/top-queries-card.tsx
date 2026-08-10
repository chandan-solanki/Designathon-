import { m } from "framer-motion";
import { useMemo } from "react";

import { DURATION, EASE_OUT } from "@/lib/motion";
import type { AuditEntry } from "@/types/audit";

const TOP_N = 5;
const QUERY_ACTIONS = new Set(["chat.query", "search.query"]);

// "Top searched documents" isn't derivable from the current API surface —
// AuditEntry.retrieved_chunk_ids are opaque chunk UUIDs with no
// client-visible mapping back to a document (see docs/IMPLEMENTATION_ROADMAP.md
// Sprint 13 scoping notes). Query *text* frequency is real, org-wide (the
// audit log is admin-scoped across all users, unlike per-user chat session
// history), and answers the same underlying "what does everyone keep asking
// about" question.
export function TopQueriesCard({ entries }: { entries: AuditEntry[] }) {
  const topQueries = useMemo(() => {
    const counts = new Map<string, number>();
    for (const entry of entries) {
      if (!QUERY_ACTIONS.has(entry.action) || !entry.query) continue;
      const key = entry.query.trim().toLowerCase();
      if (!key) continue;
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, TOP_N);
  }, [entries]);

  if (topQueries.length === 0) {
    return <p className="py-6 text-center text-sm text-muted-foreground">No queries recorded yet.</p>;
  }

  const maxCount = topQueries[0][1];

  return (
    <div className="flex flex-col gap-2.5">
      {topQueries.map(([query, count]) => (
        <div key={query} className="flex flex-col gap-1">
          <div className="flex items-center justify-between gap-2 text-sm">
            <span className="truncate text-foreground" title={query}>
              {query}
            </span>
            <span className="shrink-0 font-mono text-xs text-muted-foreground">{count}</span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
            <m.div
              className="h-full rounded-full bg-primary"
              initial={{ width: 0 }}
              animate={{ width: `${(count / maxCount) * 100}%` }}
              transition={{ duration: DURATION.slow, ease: EASE_OUT }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
