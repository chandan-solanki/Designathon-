"use client";

import { Loader2Icon, SearchIcon, ShieldCheckIcon } from "lucide-react";

import { CitationFooter } from "@/components/chat/citation-footer";
import { citationElementId, scrollToAndFlashCitation } from "@/components/chat/citation-utils";
import type { DisplayMessage } from "@/hooks/use-chat-stream";
import { cn } from "@/lib/utils";

// Mirrors NO_ANSWER_RESPONSE in backend/app/domain/services/prompt_builder.py
// — the prompt instructs the model to reply with this exact sentence
// whenever the retrieved context doesn't actually answer the question, so
// it's also what the backend's hardcoded zero-chunks fallback uses.
const NO_ANSWER_TEXT = "I couldn't find that information in the uploaded documents.";

function renderContentWithCitations(content: string, citationCount: number, messageId: string) {
  if (citationCount === 0) return content;

  const parts = content.split(/(\[\d+\])/g);
  return parts.map((part, i) => {
    const match = part.match(/^\[(\d+)\]$/);
    if (!match) return <span key={i}>{part}</span>;

    const n = Number(match[1]);
    if (n < 1 || n > citationCount) return <span key={i}>{part}</span>;

    const targetId = citationElementId(messageId, n);
    return (
      <a
        key={i}
        href={`#${targetId}`}
        onClick={(e) => {
          e.preventDefault();
          scrollToAndFlashCitation(targetId);
        }}
        className="mx-0.5 rounded border border-primary/20 bg-primary/10 px-1 py-px font-mono text-[11px] text-primary hover:bg-primary/20"
      >
        [{n}]
      </a>
    );
  });
}

export function MessageBubble({ message }: { message: DisplayMessage }) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] rounded-lg border border-border bg-muted px-3.5 py-2.5 text-[15px] text-foreground">
          {message.content}
        </div>
      </div>
    );
  }

  const citationCount = message.citationCount ?? message.citations.length;
  const isWaiting = message.phase === "waiting";
  const isResolving = message.phase === "resolving";
  const isNoAnswer = message.phase === "done" && message.content.trim() === NO_ANSWER_TEXT;

  return (
    <div className="flex gap-3.5">
      <div
        className={cn(
          "flex size-[26px] shrink-0 items-center justify-center rounded-full bg-primary",
          isNoAnswer && "bg-muted",
          message.isStreaming && "animate-pulse"
        )}
      >
        <ShieldCheckIcon className={cn("size-3.5 text-primary-foreground", isNoAnswer && "text-muted-foreground")} />
      </div>

      <div className="min-w-0 flex-1">
        {isWaiting && (
          <div className="flex items-center gap-1.5 font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">
            <SearchIcon className="size-3 animate-pulse" />
            Searching knowledge base…
          </div>
        )}

        {!isWaiting && message.isStreaming && (
          <div className="mb-1 flex items-center gap-1.5 font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">
            <span className="size-1 rounded-full bg-primary" />
            {citationCount > 0
              ? `Generating from ${citationCount} source${citationCount === 1 ? "" : "s"}`
              : "Generating"}
          </div>
        )}

        {!isWaiting && (
          <p className="m-0 text-[15.5px] leading-[1.68] text-foreground">
            {renderContentWithCitations(message.content, citationCount, message.id)}
            {message.isStreaming && !isResolving && (
              <span className="ml-0.5 inline-block h-[15px] w-[2px] translate-y-[3px] animate-blink-cursor bg-primary" />
            )}
          </p>
        )}

        {isResolving && (
          <div className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
            <Loader2Icon className="size-3 animate-spin" />
            resolving citations…
          </div>
        )}

        {message.phase === "done" && <CitationFooter citations={message.citations} messageId={message.id} />}
      </div>
    </div>
  );
}
