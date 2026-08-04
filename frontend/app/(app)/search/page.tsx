"use client";

import { FileTextIcon, SearchIcon } from "lucide-react";
import { useState } from "react";

import { HighlightedText } from "@/components/search/highlighted-text";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState("5");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const searchMutation = useSearch();
  const documentsQuery = useDocuments();

  const filenameByDocId = new Map((documentsQuery.data ?? []).map((d) => [d.id, d.filename]));

  function handleSearch() {
    if (!query.trim()) return;
    setSubmittedQuery(query.trim());
    searchMutation.mutate({ query: query.trim(), topK: Number(topK) });
  }

  const results = searchMutation.data?.results ?? [];

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6 p-4 sm:p-6">
      <div>
        <h1 className="font-heading text-xl font-semibold text-foreground">Search Explorer</h1>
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

      <div className="flex flex-col gap-3">
        {searchMutation.isPending &&
          Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-24 w-full rounded-xl" />)}

        {searchMutation.isSuccess && results.length === 0 && (
          <Card className="p-8 text-center">
            <p className="text-sm text-foreground">Nothing found in the knowledge base for this query.</p>
            <p className="mt-1 text-xs text-muted-foreground">
              This may also mean the matching documents exist but aren&apos;t tagged for your access groups —
              access control filters results silently, with no separate &quot;access denied&quot; state.
            </p>
          </Card>
        )}

        {results.map((result) => (
          <Card key={result.chunk_id} className="gap-2 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-1.5 text-sm font-medium text-foreground">
                <FileTextIcon className="size-3.5 shrink-0 text-muted-foreground" />
                <span className="truncate">{filenameByDocId.get(result.document_id) ?? result.document_id}</span>
              </div>
              <Badge variant="outline" className="shrink-0 font-mono">
                {result.score.toFixed(3)}
              </Badge>
            </div>
            <div className="flex flex-wrap gap-1.5 text-xs text-muted-foreground">
              {result.section_heading && <span>{result.section_heading}</span>}
              {result.page_number != null && <span>· Page {result.page_number}</span>}
            </div>
            <CardContent className="px-0 text-sm leading-relaxed text-foreground/90">
              <HighlightedText text={result.text} query={submittedQuery} />
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
