"use client";

import { SearchIcon, SearchXIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { ChunkCard } from "@/components/search/chunk-card";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocuments } from "@/hooks/use-documents";
import { useSearch } from "@/hooks/use-search";

const TOP_K_OPTIONS = ["3", "5", "10", "20"];
const ALL = "all";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState("5");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [documentFilter, setDocumentFilter] = useState(ALL);
  const [pageFilter, setPageFilter] = useState(ALL);
  const searchMutation = useSearch();
  const documentsQuery = useDocuments();

  const filenameByDocId = useMemo(
    () => new Map((documentsQuery.data ?? []).map((d) => [d.id, d.filename])),
    [documentsQuery.data]
  );

  function runSearch(q: string, k: number) {
    setSubmittedQuery(q);
    setDocumentFilter(ALL);
    setPageFilter(ALL);
    searchMutation.mutate({ query: q, topK: k });
  }

  function handleSearch() {
    if (!query.trim()) return;
    runSearch(query.trim(), Number(topK));
  }

  const results = useMemo(() => searchMutation.data?.results ?? [], [searchMutation.data]);

  // Client-side post-filters over the already-returned top-K results — the
  // backend contract can't change this sprint, so these narrow what came
  // back rather than issuing a filtered retrieval.
  const documentOptions = useMemo(
    () => Array.from(new Set(results.map((r) => r.document_id))),
    [results]
  );
  const pageOptions = useMemo(
    () =>
      Array.from(new Set(results.map((r) => r.page_number).filter((p): p is number => p != null))).sort(
        (a, b) => a - b
      ),
    [results]
  );
  const filteredResults = results.filter(
    (r) =>
      (documentFilter === ALL || r.document_id === documentFilter) &&
      (pageFilter === ALL || String(r.page_number) === pageFilter)
  );

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6 p-4 sm:p-6">
      <div>
        <h1 className="font-heading text-display text-foreground">Search Explorer</h1>
        <p className="text-sm text-muted-foreground">
          Raw hybrid retrieval, no generation — useful for checking what the knowledge base actually
          returns for a query, filtered to documents your groups can access.
        </p>
      </div>

      <div className="flex gap-2">
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSearch()}
          placeholder="Search the knowledge base…"
          className="flex-1"
        />
        <Select value={topK} onValueChange={(value) => value && setTopK(value)}>
          <SelectTrigger className="w-24">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {TOP_K_OPTIONS.map((k) => (
              <SelectItem key={k} value={k}>
                Top {k}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button onClick={handleSearch} disabled={searchMutation.isPending || !query.trim()}>
          <SearchIcon />
          Search
        </Button>
      </div>

      {results.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <Select value={documentFilter} onValueChange={(v) => v && setDocumentFilter(v)}>
            <SelectTrigger className="w-48">
              <SelectValue placeholder="All documents">
                {(v: string) => (v === ALL ? "All documents" : (filenameByDocId.get(v) ?? v))}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>All documents</SelectItem>
              {documentOptions.map((id) => (
                <SelectItem key={id} value={id}>
                  {filenameByDocId.get(id) ?? id}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={pageFilter} onValueChange={(v) => v && setPageFilter(v)}>
            <SelectTrigger className="w-32">
              <SelectValue placeholder="All pages">
                {(v: string) => (v === ALL ? "All pages" : `Page ${v}`)}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>All pages</SelectItem>
              {pageOptions.map((p) => (
                <SelectItem key={p} value={String(p)}>
                  Page {p}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <span className="text-xs text-muted-foreground">
            {filteredResults.length} of {results.length} results
          </span>
        </div>
      )}

      <div className="flex flex-col gap-3">
        {searchMutation.isPending &&
          Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-24 w-full rounded-xl" />)}

        {searchMutation.isError && (
          <ErrorState error={searchMutation.error} onRetry={() => runSearch(submittedQuery, Number(topK))} />
        )}

        {searchMutation.isSuccess && results.length === 0 && (
          <EmptyState
            icon={SearchXIcon}
            title="Nothing found in the knowledge base for this query"
            description={
              'This may also mean matching documents exist but aren\'t tagged for your access groups — access control filters results silently, with no separate "access denied" state.'
            }
          />
        )}

        {searchMutation.isSuccess && results.length > 0 && filteredResults.length === 0 && (
          <EmptyState icon={SearchXIcon} title="No results match the current filters" />
        )}

        {filteredResults.map((result) => (
          <ChunkCard
            key={result.chunk_id}
            result={result}
            filename={filenameByDocId.get(result.document_id) ?? result.document_id}
            query={submittedQuery}
          />
        ))}
      </div>
    </div>
  );
}
