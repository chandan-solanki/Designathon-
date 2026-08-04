"use client";

import Link from "next/link";

import { citationElementId } from "@/components/chat/citation-utils";
import { Button } from "@/components/ui/button";
import { FileIcon } from "@/components/documents/file-icon";
import { useAuth } from "@/hooks/use-auth";
import type { Citation } from "@/types/chat";
import { isAdmin } from "@/types/auth";

export function CitationFooter({ citations, messageId }: { citations: Citation[]; messageId: string }) {
  const { user } = useAuth();
  if (citations.length === 0) return null;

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
        {citations.map((citation, index) => (
          <div
            key={`${citation.document_id}-${index}`}
            id={citationElementId(messageId, index + 1)}
            className="flex items-center gap-3 rounded-lg border border-border p-3 transition-colors hover:border-primary/30 hover:bg-primary/5"
          >
            <span className="shrink-0 rounded border border-primary/20 bg-primary/10 px-1 py-px font-mono text-[11px] text-primary">
              [{index + 1}]
            </span>
            <FileIcon filename={citation.filename} className="size-3.5 shrink-0 text-muted-foreground" />
            <div className="min-w-0 flex-1">
              <div className="truncate text-citation-filename text-foreground">{citation.filename}</div>
              <div className="truncate text-citation-meta text-muted-foreground">
                {[citation.section_heading, citation.page_number != null ? `p. ${citation.page_number}` : null]
                  .filter(Boolean)
                  .join(" · ")}
              </div>
            </div>
            {isAdmin(user) && (
              <Button
                render={<Link href={`/documents?doc=${citation.document_id}`} />}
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
    </div>
  );
}
