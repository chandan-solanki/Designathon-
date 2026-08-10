"use client";

import { formatDistanceToNow } from "date-fns";
import { m } from "framer-motion";
import {
  FileMinusIcon,
  FileUpIcon,
  MessageSquareIcon,
  RefreshCwIcon,
  SearchIcon,
  ScrollTextIcon,
  type LucideIcon,
} from "lucide-react";
import { memo } from "react";

import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDuration } from "@/lib/dashboard-metrics";
import { staggerContainer, staggerItem } from "@/lib/motion";
import { cn } from "@/lib/utils";
import type { AuditEntry } from "@/types/audit";

const ACTION_PRESENTATION: Record<string, { icon: LucideIcon; tone: string; verb: string }> = {
  "chat.query": { icon: MessageSquareIcon, tone: "text-chart-1 bg-chart-1/10", verb: "Question answered" },
  "search.query": { icon: SearchIcon, tone: "text-chart-3 bg-chart-3/10", verb: "Search run" },
  "document.upload": { icon: FileUpIcon, tone: "text-success bg-success/10", verb: "Document uploaded" },
  "document.reindex": { icon: RefreshCwIcon, tone: "text-warning bg-warning/12", verb: "Document reindexed" },
  "document.delete": { icon: FileMinusIcon, tone: "text-destructive bg-destructive/10", verb: "Document removed" },
};

const FALLBACK = { icon: ScrollTextIcon, tone: "text-muted-foreground bg-muted", verb: "Activity" };

function describe(entry: AuditEntry): string {
  const presentation = ACTION_PRESENTATION[entry.action] ?? FALLBACK;
  if (entry.query) return entry.query;
  return entry.detail ?? presentation.verb;
}

export const ActivityTimeline = memo(function ActivityTimeline({
  entries,
  isLoading,
}: {
  entries: AuditEntry[];
  isLoading?: boolean;
}) {
  if (isLoading) {
    return (
      <div className="flex flex-col gap-3">
        {Array.from({ length: 5 }, (_, i) => (
          <div key={i} className="flex items-center gap-3">
            <Skeleton className="size-8 shrink-0 rounded-full" />
            <Skeleton className="h-4 flex-1" />
          </div>
        ))}
      </div>
    );
  }

  if (entries.length === 0) {
    return <EmptyState icon={ScrollTextIcon} title="No activity yet" className="py-8" />;
  }

  return (
    <m.ol variants={staggerContainer} initial="hidden" animate="visible" className="flex flex-col">
      {entries.map((entry, index) => {
        const presentation = ACTION_PRESENTATION[entry.action] ?? FALLBACK;
        const Icon = presentation.icon;
        const isLast = index === entries.length - 1;

        return (
          <m.li key={entry.id} variants={staggerItem} className="flex gap-3">
            {/* Rail: the connector is a sibling of the dot rather than a
                border on the row, so it stops cleanly at the last item. */}
            <div className="flex flex-col items-center">
              <span
                className={cn(
                  "flex size-8 shrink-0 items-center justify-center rounded-full",
                  presentation.tone
                )}
              >
                <Icon className="size-3.5" aria-hidden="true" />
              </span>
              {!isLast && <span className="w-px flex-1 bg-border" aria-hidden="true" />}
            </div>

            <div className={cn("flex min-w-0 flex-1 flex-col gap-0.5", isLast ? "pb-0" : "pb-4")}>
              <div className="flex items-baseline justify-between gap-3">
                <span className="truncate text-sm text-foreground" title={describe(entry)}>
                  {describe(entry)}
                </span>
                <time
                  dateTime={entry.timestamp}
                  className="text-label-sm shrink-0 tabular-nums text-muted-foreground"
                >
                  {formatDistanceToNow(new Date(entry.timestamp), { addSuffix: true })}
                </time>
              </div>
              <span className="text-label-sm truncate text-muted-foreground">
                {presentation.verb} · {entry.user_id}
                {entry.latency_ms != null && ` · ${formatDuration(entry.latency_ms)}`}
                {entry.retrieved_chunk_ids.length > 0 &&
                  ` · ${entry.retrieved_chunk_ids.length} chunk${entry.retrieved_chunk_ids.length === 1 ? "" : "s"}`}
              </span>
            </div>
          </m.li>
        );
      })}
    </m.ol>
  );
});
