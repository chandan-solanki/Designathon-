"use client";

import { format } from "date-fns";
import { Loader2Icon, RotateCcwIcon, SearchIcon, ShieldCheckIcon } from "lucide-react";
import dynamic from "next/dynamic";
import { memo } from "react";

import { CitationFooter } from "@/components/chat/citation-footer";
import { TypingIndicator } from "@/components/chat/typing-indicator";
import { Button } from "@/components/ui/button";
import { CopyButton } from "@/components/ui/copy-button";
import type { DisplayMessage } from "@/hooks/use-chat-stream";
import { cn } from "@/lib/utils";

// react-markdown + rehype-highlight + highlight.js is one of the heavier
// leaves in the chat bundle — split it out so a page that never opens chat
// never pays for it.
const MarkdownRenderer = dynamic(
  () => import("@/components/chat/markdown-renderer").then((m) => m.MarkdownRenderer),
  { loading: () => <p className="font-content text-chat-assistant text-foreground/60">…</p> }
);

// Mirrors NO_ANSWER_RESPONSE in backend/app/domain/services/prompt_builder.py
// — the prompt instructs the model to reply with this exact sentence
// whenever the retrieved context doesn't actually answer the question, so
// it's also what the backend's hardcoded zero-chunks fallback uses.
const NO_ANSWER_TEXT = "I couldn't find that information in the uploaded documents.";

function formatTimestamp(createdAt: number) {
  return format(new Date(createdAt), "h:mm a");
}

export const MessageBubble = memo(function MessageBubble({
  message,
  isLast,
  onRegenerate,
}: {
  message: DisplayMessage;
  isLast?: boolean;
  onRegenerate?: () => void;
}) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <div className="group/message flex flex-col items-end gap-1">
        <div className="max-w-[80%] rounded-lg border border-border bg-muted px-3.5 py-2.5 text-chat-user text-foreground">
          {message.content}
        </div>
        <div className="flex items-center gap-1.5 opacity-0 transition-opacity group-hover/message:opacity-100">
          <span className="text-[11px] text-muted-foreground">{formatTimestamp(message.createdAt)}</span>
          <CopyButton value={message.content} label="Copy message" />
        </div>
      </div>
    );
  }

  const citationCount = message.citationCount ?? message.citations.length;
  const isWaiting = message.phase === "waiting";
  const isResolving = message.phase === "resolving";
  const isDone = message.phase === "done";
  const isNoAnswer = isDone && message.content.trim() === NO_ANSWER_TEXT;

  return (
    <div className="group/message flex gap-3.5">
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
          <div className="flex items-center gap-2.5 font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">
            <SearchIcon className="size-3" />
            Searching knowledge base…
            <TypingIndicator />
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
          <div className="relative">
            <MarkdownRenderer content={message.content} citationCount={citationCount} messageId={message.id} />
            {message.isStreaming && !isResolving && (
              <span className="ml-0.5 inline-block h-[15px] w-[2px] translate-y-[3px] animate-blink-cursor bg-primary" />
            )}
          </div>
        )}

        {isResolving && (
          <div className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
            <Loader2Icon className="size-3 animate-spin" />
            resolving citations…
          </div>
        )}

        {isDone && <CitationFooter citations={message.citations} messageId={message.id} />}

        {isDone && (
          <div className="mt-2 flex items-center gap-1.5 opacity-0 transition-opacity group-hover/message:opacity-100">
            <span className="text-[11px] text-muted-foreground">{formatTimestamp(message.createdAt)}</span>
            <CopyButton value={message.content} label="Copy message" />
            {isLast && onRegenerate && (
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                aria-label="Regenerate response"
                onClick={onRegenerate}
                className="text-muted-foreground"
              >
                <RotateCcwIcon />
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
});
