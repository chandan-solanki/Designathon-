"use client";

import { format, intervalToDuration } from "date-fns";
import { CircleAlertIcon, SearchIcon, SearchXIcon } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ChunkCard } from "@/components/search/chunk-card";
import { ErrorState } from "@/components/ui/error-state";
import { DocumentStatusBadge } from "@/components/documents/status-badge";
import { FileIcon } from "@/components/documents/file-icon";
import { Input } from "@/components/ui/input";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocument } from "@/hooks/use-documents";
import { useSearch } from "@/hooks/use-search";
import { getDocumentSize } from "@/lib/document-size-cache";
import { formatBytes } from "@/lib/format";

const INSIDE_SEARCH_TOP_K = 25;

function Field({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs text-muted-foreground">{label}</span>
      <div className="text-sm text-foreground">{value}</div>
    </div>
  );
}

function formatProcessingDuration(uploadedAt: string, updatedAt: string): string {
  const start = new Date(uploadedAt);
  const end = new Date(updatedAt);
  const ms = end.getTime() - start.getTime();
  if (ms < 1000) return `${ms} ms`;
  const duration = intervalToDuration({ start, end });
  const parts: string[] = [];
  if (duration.hours) parts.push(`${duration.hours}h`);
  if (duration.minutes) parts.push(`${duration.minutes}m`);
  if (duration.seconds || parts.length === 0) parts.push(`${duration.seconds ?? 0}s`);
  return parts.join(" ");
}

// There's no per-document endpoint to "list all chunks" — this reuses the
// general POST /search endpoint (same as Search Explorer) with a generous
// top_k, then filters client-side to this one document's results, exactly
// like Search Explorer's own document filter, just inverted (fixed
// document, free-text query) instead of the other way around.
function DocumentInlineSearch({ documentId, filename }: { documentId: string; filename: string }) {
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const searchMutation = useSearch();

  function handleSearch() {
    if (!query.trim()) return;
    setSubmitted(query.trim());
    searchMutation.mutate({ query: query.trim(), topK: INSIDE_SEARCH_TOP_K });
  }

  const results = (searchMutation.data?.results ?? []).filter((r) => r.document_id === documentId);

  return (
    <div className="flex flex-col gap-2">
      <span className="text-xs text-muted-foreground">Search inside this document</span>
      <div className="flex gap-2">
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSearch()}
          placeholder="Find a passage…"
          className="flex-1"
        />
        <Button size="sm" onClick={handleSearch} disabled={searchMutation.isPending || !query.trim()}>
          <SearchIcon />
          Search
        </Button>
      </div>

      {searchMutation.isPending && <Skeleton className="h-16 w-full rounded-lg" />}

      {searchMutation.isSuccess && results.length === 0 && (
        <div className="flex items-center gap-2 rounded-lg border border-dashed border-border p-3 text-xs text-muted-foreground">
          <SearchXIcon className="size-3.5 shrink-0" />
          No matching passages found in this document.
        </div>
      )}

      <div className="flex flex-col gap-2">
        {results.map((result) => (
          <ChunkCard key={result.chunk_id} result={result} filename={filename} query={submitted} />
        ))}
      </div>
    </div>
  );
}

export function DocumentDetailSheet({
  documentId,
  onOpenChange,
}: {
  documentId: string | null;
  onOpenChange: (open: boolean) => void;
}) {
  const { data: document, isLoading, isError, error, refetch } = useDocument(documentId ?? undefined);
  const size = document ? getDocumentSize(document.id) : undefined;

  return (
    <Sheet open={documentId !== null} onOpenChange={onOpenChange}>
      <SheetContent>
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            {document && <FileIcon filename={document.filename} className="size-4 text-muted-foreground" />}
            Document details
          </SheetTitle>
          <SheetDescription>Metadata as stored by the ingestion pipeline.</SheetDescription>
        </SheetHeader>

        <div className="flex flex-col gap-4 overflow-y-auto px-4 pb-4">
          {isLoading && (
            <>
              <Skeleton className="h-5 w-3/4" />
              <Skeleton className="h-5 w-1/2" />
              <Skeleton className="h-5 w-2/3" />
            </>
          )}

          {isError && <ErrorState error={error} onRetry={() => refetch()} />}

          {document && (
            <>
              <Field label="Filename" value={document.filename} />
              <Field label="Status" value={<DocumentStatusBadge status={document.status} />} />
              <Field label="Content type" value={document.content_type} />
              <Field label="Size" value={size != null ? formatBytes(size) : "— (not uploaded from this browser)"} />
              {document.status === "indexed" && (
                <Field
                  label="Processing duration"
                  value={formatProcessingDuration(document.uploaded_at, document.updated_at)}
                />
              )}
              <Field
                label="ACL tags"
                value={
                  <div className="flex flex-wrap gap-1.5">
                    {document.acl_tags.map((tag) => (
                      <Badge key={tag} variant="outline">
                        {tag}
                      </Badge>
                    ))}
                  </div>
                }
              />
              <Field label="Uploaded by" value={document.uploaded_by} />
              <Field label="Uploaded at" value={format(new Date(document.uploaded_at), "PPpp")} />
              <Field label="Last updated" value={format(new Date(document.updated_at), "PPpp")} />
              <Field label="Document ID" value={<code className="text-xs">{document.id}</code>} />
              {document.error_message && (
                <div className="flex items-start gap-2 rounded-lg bg-destructive/10 p-3 text-sm text-destructive">
                  <CircleAlertIcon className="mt-0.5 size-4 shrink-0" />
                  <span>{document.error_message}</span>
                </div>
              )}

              {document.status === "indexed" && (
                <div className="border-t border-border pt-4">
                  <DocumentInlineSearch documentId={document.id} filename={document.filename} />
                </div>
              )}
            </>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
