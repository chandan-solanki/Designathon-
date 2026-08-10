"use client";

import { formatDistanceToNow } from "date-fns";
import { memo } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import type { KnowledgeBaseMetrics } from "@/lib/dashboard-metrics";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-label-sm text-muted-foreground">{label}</dt>
      <dd className="truncate text-sm font-medium tabular-nums text-foreground" title={hint ?? value}>
        {value}
      </dd>
    </div>
  );
}

/** Pipeline composition as a single stacked bar — indexed / in-flight /
 *  failed. Reads at a glance and needs no legend beyond the counts below it. */
function PipelineBar({ metrics }: { metrics: KnowledgeBaseMetrics }) {
  const total = metrics.documentsTotal;
  if (total === 0) return null;

  const segments = [
    { key: "indexed", count: metrics.documentsIndexed, className: "bg-success" },
    { key: "processing", count: metrics.processing, className: "bg-chart-1" },
    { key: "failed", count: metrics.failed, className: "bg-destructive" },
  ].filter((segment) => segment.count > 0);

  return (
    <div
      className="flex h-2 w-full gap-0.5 overflow-hidden rounded-full bg-muted"
      role="img"
      aria-label={`${metrics.documentsIndexed} of ${total} documents indexed, ${metrics.processing} processing, ${metrics.failed} failed`}
    >
      {segments.map((segment) => (
        <span
          key={segment.key}
          className={cn("h-full rounded-full transition-[width] duration-500 ease-out", segment.className)}
          style={{ width: `${(segment.count / total) * 100}%` }}
        />
      ))}
    </div>
  );
}

export const KnowledgeBaseCard = memo(function KnowledgeBaseCard({
  metrics,
  isLoading,
}: {
  metrics: KnowledgeBaseMetrics;
  isLoading?: boolean;
}) {
  if (isLoading) {
    return (
      <section className="flex h-full flex-col gap-4 rounded-2xl bg-card p-5 ring-1 ring-foreground/8 dark:ring-foreground/12">
        <Skeleton className="h-5 w-40" />
        <Skeleton className="h-2 w-full" />
        <div className="grid grid-cols-2 gap-4">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </div>
      </section>
    );
  }

  const { documentsIndexed, documentsTotal, knownBytes, knownSizeCount } = metrics;

  return (
    <section
      aria-labelledby="knowledge-base-heading"
      className="flex h-full flex-col gap-4 rounded-2xl bg-card p-5 ring-1 ring-foreground/8 dark:ring-foreground/12"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="knowledge-base-heading" className="font-heading text-card-title text-foreground">
          Knowledge base
        </h2>
        <span className="text-label-sm shrink-0 tabular-nums text-muted-foreground">
          {documentsIndexed} of {documentsTotal} indexed
        </span>
      </div>

      <PipelineBar metrics={metrics} />

      {documentsTotal > 0 && (
        <ul className="flex flex-wrap items-center gap-x-4 gap-y-1">
          {[
            { label: "Indexed", count: metrics.documentsIndexed, dot: "bg-success" },
            { label: "Processing", count: metrics.processing, dot: "bg-chart-1" },
            { label: "Failed", count: metrics.failed, dot: "bg-destructive" },
          ].map((item) => (
            <li key={item.label} className="text-label-sm flex items-center gap-1.5 text-muted-foreground">
              <span className={cn("size-2 rounded-full", item.dot)} aria-hidden="true" />
              {item.label}
              <span className="font-medium tabular-nums text-foreground">{item.count}</span>
            </li>
          ))}
        </ul>
      )}

      <dl className="grid flex-1 grid-cols-2 content-start gap-x-4 gap-y-4 sm:grid-cols-3">
        <Stat label="Documents indexed" value={documentsIndexed.toLocaleString()} />
        <Stat
          label="Chunks retrieved"
          value={metrics.distinctChunksRetrieved.toLocaleString()}
          hint="Distinct chunks ever returned by a query — a floor on corpus reach, not the total indexed"
        />
        <Stat
          label="Chunks per answer"
          value={metrics.averageChunksPerAnswer === null ? "—" : metrics.averageChunksPerAnswer.toFixed(1)}
        />
        <Stat
          label="Storage used"
          value={knownSizeCount === 0 ? "—" : formatBytes(knownBytes)}
          hint={`Known for ${knownSizeCount} of ${documentsTotal} documents`}
        />
        <Stat
          label="Last upload"
          value={
            metrics.lastUploadedAt
              ? formatDistanceToNow(new Date(metrics.lastUploadedAt), { addSuffix: true })
              : "—"
          }
        />
        <Stat
          label="Largest document"
          value={metrics.largest ? formatBytes(metrics.largest.bytes) : "—"}
          hint={metrics.largest?.filename}
        />
      </dl>

      {metrics.newest && (
        <p className="text-label-sm truncate border-t border-border/60 pt-3 text-muted-foreground">
          Newest: <span className="text-foreground">{metrics.newest.filename}</span>
        </p>
      )}

      {knownSizeCount < documentsTotal && (
        // The list endpoint returns no file size, so totals cover only files
        // uploaded from this browser (lib/document-size-cache.ts).
        <p className="text-label-sm text-muted-foreground">
          Sizes are tracked client-side and known for {knownSizeCount} of {documentsTotal} document
          {documentsTotal === 1 ? "" : "s"}.
        </p>
      )}
    </section>
  );
});
