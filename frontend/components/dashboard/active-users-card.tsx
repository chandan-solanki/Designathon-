import { m } from "framer-motion";
import { useMemo } from "react";

import { DURATION, EASE_OUT } from "@/lib/motion";
import { DEMO_PERSONAS } from "@/types/auth";
import type { AuditEntry } from "@/types/audit";

const TOP_N = 5;

function displayName(userId: string): string {
  return DEMO_PERSONAS.find((p) => p.email === userId)?.displayName ?? userId;
}

export function ActiveUsersCard({ entries }: { entries: AuditEntry[] }) {
  const topUsers = useMemo(() => {
    const counts = new Map<string, number>();
    for (const entry of entries) {
      counts.set(entry.user_id, (counts.get(entry.user_id) ?? 0) + 1);
    }
    return Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, TOP_N);
  }, [entries]);

  if (topUsers.length === 0) {
    return <p className="py-6 text-center text-sm text-muted-foreground">No activity recorded yet.</p>;
  }

  const maxCount = topUsers[0][1];

  return (
    <div className="flex flex-col gap-2.5">
      {topUsers.map(([userId, count]) => (
        <div key={userId} className="flex flex-col gap-1">
          <div className="flex items-center justify-between gap-2 text-sm">
            <span className="truncate text-foreground">{displayName(userId)}</span>
            <span className="shrink-0 font-mono text-xs text-muted-foreground">
              {count} action{count === 1 ? "" : "s"}
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
            <m.div
              className="h-full rounded-full bg-chart-2"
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
