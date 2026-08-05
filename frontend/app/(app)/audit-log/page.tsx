"use client";

import { format } from "date-fns";
import { ScrollTextIcon } from "lucide-react";
import { useState } from "react";

import { AdminGuard } from "@/components/layout/admin-guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAuditLog } from "@/hooks/use-audit-log";
import { useInfiniteScrollTrigger } from "@/hooks/use-infinite-scroll-trigger";
import { DEMO_PERSONAS } from "@/types/auth";

const LIMIT_STEP = 50;

export default function AuditLogPage() {
  const [userId, setUserId] = useState<string>("all");
  const [limit, setLimit] = useState(LIMIT_STEP);

  const {
    data: entries,
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useAuditLog({
    userId: userId === "all" ? undefined : userId,
    limit,
  });

  const hasMore = Boolean(entries && entries.length >= limit);
  // The functional updater form (`l => l + STEP`) is what makes it safe for
  // this callback's identity to go stale inside the observer's closure (see
  // the hook's own comment) — it never needs to read the latest `limit`
  // from render scope.
  const sentinelRef = useInfiniteScrollTrigger(() => setLimit((l) => l + LIMIT_STEP), hasMore && !isFetching);

  return (
    <AdminGuard>
      <div className="mx-auto flex max-w-5xl flex-col gap-4 p-4 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="font-heading text-display text-foreground">Audit Log</h1>
            <p className="text-sm text-muted-foreground">Every search, chat, and document action, with who did it.</p>
          </div>
          <Select
            value={userId}
            onValueChange={(value) => {
              setUserId(value ?? "all");
              setLimit(LIMIT_STEP);
            }}
          >
            <SelectTrigger className="w-48">
              <SelectValue placeholder="All users" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All users</SelectItem>
              {DEMO_PERSONAS.map((persona) => (
                <SelectItem key={persona.email} value={persona.email}>
                  {persona.displayName}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="overflow-hidden rounded-xl ring-1 ring-foreground/10">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Timestamp</TableHead>
                <TableHead>User</TableHead>
                <TableHead>Action</TableHead>
                <TableHead>Query</TableHead>
                <TableHead>Chunks</TableHead>
                <TableHead>Latency</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading &&
                Array.from({ length: 6 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={6}>
                      <Skeleton className="h-6 w-full" />
                    </TableCell>
                  </TableRow>
                ))}

              {isError && (
                <TableRow>
                  <TableCell colSpan={6} className="p-0">
                    <ErrorState error={error} onRetry={() => refetch()} className="rounded-none border-none" />
                  </TableCell>
                </TableRow>
              )}

              {!isLoading && !isError && entries?.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="p-0">
                    <EmptyState icon={ScrollTextIcon} title="No audit entries for this filter yet" />
                  </TableCell>
                </TableRow>
              )}

              {!isError &&
                entries?.map((entry) => (
                <TableRow key={entry.id}>
                  <TableCell className="whitespace-nowrap text-muted-foreground">
                    {format(new Date(entry.timestamp), "PP p")}
                  </TableCell>
                  <TableCell className="max-w-40 truncate">{entry.user_id}</TableCell>
                  <TableCell>
                    <Badge variant="outline">{entry.action}</Badge>
                  </TableCell>
                  <TableCell className="max-w-64 truncate text-foreground/90">{entry.query ?? "—"}</TableCell>
                  <TableCell className="text-muted-foreground">{entry.retrieved_chunk_ids.length}</TableCell>
                  <TableCell className="text-muted-foreground">
                    {entry.latency_ms != null ? `${Math.round(entry.latency_ms)} ms` : "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>

        {hasMore && (
          <>
            {/* Auto-loads the next page once scrolled near — see
                use-infinite-scroll-trigger.ts. The button beneath it stays
                as the explicit, keyboard-reachable fallback. */}
            <div ref={sentinelRef} aria-hidden className="h-px w-full" />
            <Button variant="outline" onClick={() => setLimit((l) => l + LIMIT_STEP)} disabled={isFetching}>
              {isFetching ? "Loading…" : "Load more"}
            </Button>
          </>
        )}
      </div>
    </AdminGuard>
  );
}
