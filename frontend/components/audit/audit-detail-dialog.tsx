"use client";

import { format, formatDistanceToNow } from "date-fns";
import { ClockIcon, FileTextIcon, LayersIcon, UserIcon } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { CopyButton } from "@/components/ui/copy-button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { AuditEntry } from "@/types/audit";

/** Seconds as well as milliseconds once a query runs past a second — "12765 ms"
 *  is hard to size up at a glance. */
function formatLatency(ms: number | null): string {
  if (ms === null) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s · ${Math.round(ms).toLocaleString()} ms`;
}

function Stat({ icon: Icon, label, value }: { icon: LucideIcon; label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-label-sm flex items-center gap-1.5 text-muted-foreground">
        <Icon className="size-3.5" aria-hidden="true" />
        {label}
      </span>
      {/* wrap-break-word, not truncate: an email is the most common value here and
          "admin@example.co…" is worse than two lines. */}
      <span className="text-sm font-medium wrap-break-word tabular-nums text-foreground" title={value}>
        {value}
      </span>
    </div>
  );
}

function Field({
  label,
  badge,
  hint,
  action,
  children,
}: {
  label: string;
  /** Short state chip beside the heading, e.g. "Unchanged". */
  badge?: string;
  hint?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h3 className="text-label-sm font-medium text-muted-foreground">{label}</h3>
          {badge && (
            <span className="text-label-sm rounded-full bg-muted px-2 py-0.5 text-muted-foreground">
              {badge}
            </span>
          )}
        </div>
        {action}
      </div>
      {children}
      {hint && <p className="text-label-sm leading-relaxed text-muted-foreground">{hint}</p>}
    </section>
  );
}

export function AuditDetailDialog({
  entry,
  onOpenChange,
}: {
  /** The row being inspected, or null when the dialog is closed. */
  entry: AuditEntry | null;
  onOpenChange: (open: boolean) => void;
}) {
  if (!entry) return null;

  const timestamp = new Date(entry.timestamp);
  const chunkCount = entry.retrieved_chunk_ids.length;
  // A retrieval action that returned nothing is the system correctly declining
  // to answer, not a failure — worth saying, since an empty list otherwise
  // reads as a bug.
  const isRetrievalAction = entry.action === "chat.query" || entry.action === "search.query";
  // The backend stores a rewritten_query even when rewriting was a no-op (an
  // opening question has no history to resolve against). Rendering the same
  // sentence twice under two headings looks like a display bug, so only show
  // the section when retrieval actually saw something different.
  const wasRewritten = Boolean(entry.rewritten_query) && entry.rewritten_query !== entry.query;

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85vh] w-full max-w-[calc(100%-2rem)] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline">{entry.action}</Badge>
            <span className="text-label-sm text-muted-foreground">
              {formatDistanceToNow(timestamp, { addSuffix: true })}
            </span>
          </div>
          <DialogTitle>Audit entry</DialogTitle>
          <DialogDescription>{format(timestamp, "PPPP 'at' pp")}</DialogDescription>
        </DialogHeader>

        <div className="grid grid-cols-2 gap-4 rounded-xl bg-muted/50 p-4 sm:grid-cols-4">
          <Stat icon={UserIcon} label="User" value={entry.user_id} />
          <Stat icon={FileTextIcon} label="Action" value={entry.action} />
          <Stat icon={ClockIcon} label="Latency" value={formatLatency(entry.latency_ms)} />
          <Stat icon={LayersIcon} label="Chunks" value={chunkCount.toLocaleString()} />
        </div>

        <div className="flex flex-col gap-5">
          {entry.query && (
            <Field label="Query" action={<CopyButton value={entry.query} label="Copy query" />}>
              <p className="rounded-lg bg-muted/50 p-3 text-sm wrap-break-word text-foreground">{entry.query}</p>
            </Field>
          )}

          {entry.rewritten_query && (
            <Field
              label="Rewritten query"
              // Always rendered when stored, even when it matches the query
              // verbatim. Hiding a recorded field to avoid looking repetitive
              // is the wrong trade in an audit record — the reader can't tell
              // "absent" from "hidden", so the chip says which it is instead.
              badge={wasRewritten ? undefined : "Unchanged"}
              hint={
                wasRewritten
                  ? "What was actually sent to retrieval. A follow-up is rewritten against the conversation into a standalone question so it can match on its own; the original above is what the user typed and what was stored."
                  : "Identical to the query above. Rewriting only changes anything when there are earlier turns to resolve the question against, so an opening question passes through as typed."
              }
              action={<CopyButton value={entry.rewritten_query} label="Copy rewritten query" />}
            >
              <p className="rounded-lg bg-muted/50 p-3 text-sm wrap-break-word text-foreground">
                {entry.rewritten_query}
              </p>
            </Field>
          )}

          {entry.answer_snippet && (
            <Field label="Answer snippet" hint="The opening of the generated answer, as stored.">
              <p className="rounded-lg bg-muted/50 p-3 text-sm wrap-break-word whitespace-pre-wrap text-foreground">
                {entry.answer_snippet}
              </p>
            </Field>
          )}

          {(chunkCount > 0 || isRetrievalAction) && (
            <Field
              label={`Retrieved chunks (${chunkCount})`}
              hint={
                chunkCount > 0
                  ? "The exact passages the security-trimmed search returned and handed to the model. This is what makes the log auditable rather than merely logged — you can reconstruct precisely what was surfaced to this user."
                  : "Nothing matched above the relevance threshold, so the model was never called and the fixed no-answer response was returned."
              }
              action={
                chunkCount > 0 ? (
                  <CopyButton value={entry.retrieved_chunk_ids.join("\n")} label="Copy chunk IDs" />
                ) : undefined
              }
            >
              {chunkCount > 0 ? (
                <ol className="flex flex-col gap-1 rounded-lg bg-muted/50 p-3">
                  {entry.retrieved_chunk_ids.map((chunkId, i) => (
                    <li key={chunkId} className="flex items-baseline gap-2">
                      <span className="shrink-0 font-mono text-[11px] text-muted-foreground">
                        [{i + 1}]
                      </span>
                      <span className="truncate font-mono text-xs text-foreground" title={chunkId}>
                        {chunkId}
                      </span>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="rounded-lg bg-muted/50 p-3 text-sm text-muted-foreground">
                  No chunks retrieved.
                </p>
              )}
            </Field>
          )}

          {entry.detail && (
            <Field label="Detail">
              <p className="rounded-lg bg-muted/50 p-3 text-sm wrap-break-word text-foreground">{entry.detail}</p>
            </Field>
          )}

          <dl className="flex flex-col gap-2 border-t border-border pt-4">
            {entry.resource_id && (
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-label-sm text-muted-foreground">Resource ID</dt>
                <dd className="truncate font-mono text-xs text-foreground" title={entry.resource_id}>
                  {entry.resource_id}
                </dd>
              </div>
            )}
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-label-sm text-muted-foreground">Entry ID</dt>
              <dd className="truncate font-mono text-xs text-muted-foreground" title={entry.id}>
                {entry.id}
              </dd>
            </div>
          </dl>
        </div>

        <DialogFooter showCloseButton />
      </DialogContent>
    </Dialog>
  );
}
