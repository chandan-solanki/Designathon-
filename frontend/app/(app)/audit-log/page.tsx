"use client";

import { format } from "date-fns";
import { ChevronLeftIcon, ChevronRightIcon, ScrollTextIcon, SearchIcon } from "lucide-react";
import { useEffect, useState } from "react";

import { AuditDetailDialog } from "@/components/audit/audit-detail-dialog";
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
import type { AuditEntry } from "@/types/audit";
import { DEMO_PERSONAS } from "@/types/auth";

const PAGE_SIZES = [25, 50, 100] as const;
const DEFAULT_PAGE_SIZE = 25;

export default function AuditLogPage() {
  const [userId, setUserId] = useState<string>("all");
  const [pageSize, setPageSize] = useState<number>(DEFAULT_PAGE_SIZE);
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<AuditEntry | null>(null);

  const {
    data,
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useAuditLog({
    userId: userId === "all" ? undefined : userId,
    limit: pageSize,
    offset: page * pageSize,
  });

  const entries = data?.entries ?? [];
  const total = data?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));

  // Deleting entries or tightening the filter can strand the viewer on a page
  // that no longer exists; step back to the last real one rather than showing
  // an empty table with "Page 7 of 3".
  useEffect(() => {
    if (!isFetching && page > 0 && page >= pageCount) {
      setPage(pageCount - 1);
    }
  }, [page, pageCount, isFetching]);

  const firstRow = total === 0 ? 0 : page * pageSize + 1;
  const lastRow = page * pageSize + entries.length;
  const canPrev = page > 0 && !isFetching;
  const canNext = page + 1 < pageCount && !isFetching;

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
              setPage(0);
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
                <TableHead>
                  <span className="sr-only">Details</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading &&
                Array.from({ length: 6 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={7}>
                      <Skeleton className="h-6 w-full" />
                    </TableCell>
                  </TableRow>
                ))}

              {isError && (
                <TableRow>
                  <TableCell colSpan={7} className="p-0">
                    <ErrorState error={error} onRetry={() => refetch()} className="rounded-none border-none" />
                  </TableCell>
                </TableRow>
              )}

              {!isLoading && !isError && entries.length === 0 && (
                <TableRow>
                  <TableCell colSpan={7} className="p-0">
                    <EmptyState icon={ScrollTextIcon} title="No audit entries for this filter yet" />
                  </TableCell>
                </TableRow>
              )}

              {!isError &&
                entries.map((entry, i) => (
                  <TableRow
                    key={entry.id}
                    onClick={() => setSelected(entry)}
                    className="stagger-row cursor-pointer"
                    style={{ "--stagger-delay": `${Math.min(i, 20) * 40}ms` } as React.CSSProperties}
                  >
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
                    {/* A real button, not just the row click: a <tr> can't carry
                        button semantics without breaking the table's, so this
                        is what keyboard and screen-reader users reach. */}
                    <TableCell className="w-px">
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`View details for ${entry.action} by ${entry.user_id}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelected(entry);
                        }}
                        className="text-muted-foreground"
                      >
                        <SearchIcon className="size-3.5" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
            </TableBody>
          </Table>
        </div>

        {!isError && total > 0 && (
          <nav
            aria-label="Audit log pagination"
            className="flex flex-wrap items-center justify-between gap-3"
          >
            <p className="text-sm text-muted-foreground tabular-nums" aria-live="polite">
              Showing <span className="font-medium text-foreground">{firstRow}</span>–
              <span className="font-medium text-foreground">{lastRow}</span> of{" "}
              <span className="font-medium text-foreground">{total.toLocaleString()}</span>
            </p>

            <div className="flex items-center gap-2">
              <Select
                value={String(pageSize)}
                onValueChange={(value) => {
                  const next = Number(value);
                  if (!next) return;
                  // Keep the first visible row visible across a size change,
                  // so changing "per page" doesn't teleport you elsewhere.
                  setPage(Math.floor((page * pageSize) / next));
                  setPageSize(next);
                }}
              >
                <SelectTrigger className="w-28" aria-label="Rows per page">
                  {/* SelectValue renders the raw value ("25") on its own, which
                      reads as a stray number next to the pager. */}
                  <SelectValue>{`${pageSize} / page`}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {PAGE_SIZES.map((size) => (
                    <SelectItem key={size} value={String(size)}>
                      {size} / page
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <div className="flex items-center gap-1">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  disabled={!canPrev}
                  aria-label="Previous page"
                >
                  <ChevronLeftIcon className="size-3.5" aria-hidden="true" />
                  Prev
                </Button>
                <span className="px-2 text-sm text-muted-foreground tabular-nums">
                  Page {page + 1} of {pageCount}
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => p + 1)}
                  disabled={!canNext}
                  aria-label="Next page"
                >
                  Next
                  <ChevronRightIcon className="size-3.5" aria-hidden="true" />
                </Button>
              </div>
            </div>
          </nav>
        )}

        <AuditDetailDialog entry={selected} onOpenChange={(open) => !open && setSelected(null)} />
      </div>
    </AdminGuard>
  );
}
