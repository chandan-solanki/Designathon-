"use client";

import { ChevronDownIcon, ChevronUpIcon } from "lucide-react";
import { memo, useState } from "react";

import { FileIcon } from "@/components/documents/file-icon";
import { HighlightedText } from "@/components/search/highlighted-text";
import { ScoreBadge } from "@/components/search/score-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { CopyButton } from "@/components/ui/copy-button";
import type { SearchResult } from "@/types/search";

const COLLAPSE_THRESHOLD = 320;

export const ChunkCard = memo(function ChunkCard({
  result,
  filename,
  query,
}: {
  result: SearchResult;
  filename: string;
  query: string;
}) {
  const [expanded, setExpanded] = useState(false);
  const isLong = result.text.length > COLLAPSE_THRESHOLD;

  return (
    <Card className="gap-2 p-4 transition-shadow hover:shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5 text-citation-filename text-foreground">
          <FileIcon filename={filename} className="size-3.5 shrink-0 text-muted-foreground" />
          <span className="truncate">{filename}</span>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <ScoreBadge score={result.score} />
          <CopyButton value={result.text} label="Copy chunk" />
        </div>
      </div>
      <div className="flex flex-wrap gap-1.5 text-citation-meta text-muted-foreground">
        {result.section_heading && <span>{result.section_heading}</span>}
        {result.page_number != null && <span>· Page {result.page_number}</span>}
      </div>
      <CardContent className="px-0 text-sm leading-relaxed text-foreground/90">
        <p className={isLong && !expanded ? "line-clamp-4" : undefined}>
          <HighlightedText text={result.text} query={query} />
        </p>
        {isLong && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setExpanded((e) => !e)}
            className="mt-1 h-auto p-0 text-xs text-primary hover:bg-transparent hover:underline"
          >
            {expanded ? (
              <>
                Show less <ChevronUpIcon className="size-3" />
              </>
            ) : (
              <>
                Show more <ChevronDownIcon className="size-3" />
              </>
            )}
          </Button>
        )}
      </CardContent>
    </Card>
  );
});
