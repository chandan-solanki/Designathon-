"use client";

import { m } from "framer-motion";
import { SearchIcon, SearchXIcon } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { ChunkCard } from "@/components/search/chunk-card";
import { SearchHistoryPanel } from "@/components/search/search-history-panel";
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
import { useAuth } from "@/hooks/use-auth";
import { useDocuments } from "@/hooks/use-documents";
import { useSearch } from "@/hooks/use-search";
import { staggerContainer, staggerItem } from "@/lib/motion";
import {
  clearRecentSearches,
  getRecentSearches,
  getSavedSearches,
  isSearchSaved,
  pushRecentSearch,
  saveSearch,
  unsaveSearch,
  type SearchHistoryEntry,
} from "@/lib/search-history";

const TOP_K_OPTIONS = ["3", "5", "10", "20"];
const ALL = "all";
type SortBy = "similarity" | "filename" | "page";

export default function SearchPage() {
  const { user } = useAuth();
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState("5");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [documentFilter, setDocumentFilter] = useState(ALL);
  const [pageFilter, setPageFilter] = useState(ALL);
  const [sortBy, setSortBy] = useState<SortBy>("similarity");
  const [recent, setRecent] = useState<SearchHistoryEntry[]>([]);
  const [saved, setSaved] = useState<SearchHistoryEntry[]>([]);
  const searchMutation = useSearch();
  const documentsQuery = useDocuments();

  useEffect(() => {
    if (!user) return;
    setRecent(getRecentSearches(user.id));
    setSaved(getSavedSearches(user.id));
  }, [user]);

  const filenameByDocId = useMemo(
    () => new Map((documentsQuery.data ?? []).map((d) => [d.id, d.filename])),
    [documentsQuery.data]
  );

  function runSearch(q: string, k: number) {
    setSubmittedQuery(q);
    setDocumentFilter(ALL);
    setPageFilter(ALL);
    searchMutation.mutate({ query: q, topK: k });
    if (user) {
      pushRecentSearch(user.id, q, k);
      setRecent(getRecentSearches(user.id));
    }
  }

  function handleSearch() {
    if (!query.trim()) return;
    runSearch(query.trim(), Number(topK));
  }

  function handleRunFromHistory(entry: SearchHistoryEntry) {
    setQuery(entry.query);
    setTopK(String(entry.topK));
    runSearch(entry.query, entry.topK);
  }

  function handleToggleSave(entry: SearchHistoryEntry) {
    if (!user) return;
    if (isSearchSaved(user.id, entry.query)) unsaveSearch(user.id, entry.query);
    else saveSearch(user.id, entry.query, entry.topK);
    setSaved(getSavedSearches(user.id));
  }

  function handleClearRecent() {
    if (!user) return;
    clearRecentSearches(user.id);
    setRecent([]);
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

  // "Similarity" is a no-op — results already arrive ranked by score
  // descending (see search_service.py) — everything else is a client-side
  // re-sort of that same already-returned page.
  const sortedResults = useMemo(() => {
    if (sortBy === "similarity") return filteredResults;
    const list = [...filteredResults];
    if (sortBy === "filename") {
      list.sort((a, b) =>
        (filenameByDocId.get(a.document_id) ?? a.document_id).localeCompare(
          filenameByDocId.get(b.document_id) ?? b.document_id
        )
      );
    } else if (sortBy === "page") {
      list.sort((a, b) => (a.page_number ?? 0) - (b.page_number ?? 0));
    }
    return list;
  }, [filteredResults, sortBy, filenameByDocId]);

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

      {!query.trim() && (
        <SearchHistoryPanel
          recent={recent}
          saved={saved}
          onRun={handleRunFromHistory}
          onToggleSave={handleToggleSave}
          onClearRecent={handleClearRecent}
        />
      )}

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
          <Select value={sortBy} onValueChange={(v) => v && setSortBy(v as SortBy)}>
            <SelectTrigger className="w-36">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="similarity">Sort: Similarity</SelectItem>
              <SelectItem value="filename">Sort: Filename</SelectItem>
              <SelectItem value="page">Sort: Page</SelectItem>
            </SelectContent>
          </Select>
          <span className="text-xs text-muted-foreground">
            {filteredResults.length} of {results.length} results
          </span>
        </div>
      )}

      <div className="flex flex-col gap-3">
        {searchMutation.isPending &&
          Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} shimmer className="h-24 w-full rounded-xl" />
          ))}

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

        <m.div variants={staggerContainer} initial="hidden" animate="visible" className="flex flex-col gap-3">
          {sortedResults.map((result) => (
            <m.div key={result.chunk_id} variants={staggerItem}>
              <ChunkCard
                result={result}
                filename={filenameByDocId.get(result.document_id) ?? result.document_id}
                query={submittedQuery}
              />
            </m.div>
          ))}
        </m.div>
      </div>
    </div>
  );
}
