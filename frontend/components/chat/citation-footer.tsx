"use client";

import { ChevronDownIcon, ChevronUpIcon } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { citationElementId, scrollToAndFlashInlineCitation } from "@/components/chat/citation-utils";
import { Button } from "@/components/ui/button";
import { FileIcon } from "@/components/documents/file-icon";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useAuth } from "@/hooks/use-auth";
import type { Citation } from "@/types/chat";
import { isAdmin } from "@/types/auth";

interface CitationGroup {
  documentId: string;
  filename: string;
  entries: { citation: Citation; index: number }[];
}

const GROUP_COLLAPSE_THRESHOLD = 4;

function groupCitations(citations: Citation[]): CitationGroup[] {
  const groups = new Map<string, CitationGroup>();
  citations.forEach((citation, i) => {
    const index = i + 1;
    const existing = groups.get(citation.document_id);
    if (existing) {
      existing.entries.push({ citation, index });
    } else {
      groups.set(citation.document_id, {
        documentId: citation.document_id,
        filename: citation.filename,
        entries: [{ citation, index }],
      });
    }
  });
  return Array.from(groups.values());
}

function citationMeta(citation: Citation): string {
  return [citation.section_heading, citation.page_number != null ? `p. ${citation.page_number}` : null]
    .filter(Boolean)
    .join(" · ");
}

export function CitationFooter({ citations, messageId }: { citations: Citation[]; messageId: string }) {
  const { user } = useAuth();
  const [expanded, setExpanded] = useState(false);
  const groups = useMemo(() => groupCitations(citations), [citations]);

  if (citations.length === 0) return null;

  const visibleGroups = expanded ? groups : groups.slice(0, GROUP_COLLAPSE_THRESHOLD);
  const hiddenCount = groups.length - visibleGroups.length;

  return (
    <div className="mt-4">
      <div className="mb-2 flex items-center gap-3">
        <span className="font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">Sources</span>
        <div className="h-px flex-1 bg-border" />
        <span className="font-mono text-[10px] text-muted-foreground">
          {citations.length} source{citations.length === 1 ? "" : "s"}
        </span>
      </div>

      <div className="flex flex-col gap-2">
        {visibleGroups.map((group) => (
          <div
            key={group.documentId}
            id={citationElementId(messageId, group.entries[0].index)}
            data-citation-row
            // The hover used to be a hardcoded rgba(0,0,0,.06) drop shadow,
            // which is invisible against a dark background — a black shadow on
            // a near-black surface. A tinted fill reads on both grounds.
            className="flex items-center gap-3 rounded-lg border border-border p-3 transition-colors duration-150 hover:border-primary/40 hover:bg-primary/5"
          >
            {/* Every citation number gets an #id an inline "[n]" marker can
                jump to (see rehype-citation-links.ts), but a grouped row is
                one DOM element — ids for the group's 2nd+ index live on
                invisible in-row anchors instead of duplicating the id. */}
            {group.entries.slice(1).map(({ index }) => (
              <span key={index} id={citationElementId(messageId, index)} className="sr-only" />
            ))}
            <div className="flex shrink-0 flex-wrap gap-1">
              {group.entries.map(({ citation, index }) => (
                <Tooltip key={index}>
                  <TooltipTrigger
                    render={
                      <button
                        type="button"
                        onClick={() => scrollToAndFlashInlineCitation(messageId, index)}
                      />
                    }
                    className="cursor-pointer rounded-sm px-0.5 font-mono text-[11px] text-primary outline-none transition-colors hover:underline focus-visible:ring-2 focus-visible:ring-ring/50"
                  >
                    [{index}]
                  </TooltipTrigger>
                  <TooltipContent side="top">
                    <div className="text-center">
                      <div className="font-medium">{citation.filename}</div>
                      {citationMeta(citation) && <div className="opacity-80">{citationMeta(citation)}</div>}
                      <div className="mt-0.5 opacity-60">Click to jump to this reference</div>
                    </div>
                  </TooltipContent>
                </Tooltip>
              ))}
            </div>
            <FileIcon filename={group.filename} className="size-3.5 shrink-0 text-muted-foreground" />
            <div className="min-w-0 flex-1">
              <div className="truncate text-citation-filename text-foreground">{group.filename}</div>
              {group.entries.length > 1 ? (
                // One line per citation, each led by its own [n] — a single
                // concatenated "p.1 · Heading · p.1 · Heading" line loses
                // which fragment belongs to which reference once a document
                // is cited more than once.
                <div className="mt-0.5 flex flex-col gap-0.5">
                  {group.entries.map(({ citation, index }) => (
                    <div key={index} className="flex items-baseline gap-1.5 text-citation-meta text-muted-foreground">
                      <span className="shrink-0 font-mono text-[10px] text-muted-foreground/70">[{index}]</span>
                      <span className="truncate">{citationMeta(citation) || "—"}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="truncate text-citation-meta text-muted-foreground">
                  {citationMeta(group.entries[0].citation)}
                </div>
              )}
            </div>
            {isAdmin(user) && (
              <Button
                render={<Link href={`/documents?doc=${group.documentId}`} />}
                nativeButton={false}
                variant="outline"
                size="sm"
                className="shrink-0"
              >
                Open
              </Button>
            )}
          </div>
        ))}
      </div>

      {groups.length > GROUP_COLLAPSE_THRESHOLD && (
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => setExpanded((e) => !e)}
          className="mt-1.5 h-auto gap-1 p-0 text-xs text-muted-foreground hover:bg-transparent hover:text-foreground"
        >
          {expanded ? (
            <>
              Show fewer sources <ChevronUpIcon className="size-3" />
            </>
          ) : (
            <>
              Show all {groups.length} sources ({hiddenCount} more) <ChevronDownIcon className="size-3" />
            </>
          )}
        </Button>
      )}
    </div>
  );
}
