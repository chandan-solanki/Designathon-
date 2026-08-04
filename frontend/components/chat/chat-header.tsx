"use client";

import { useHealth } from "@/hooks/use-health";
import { cn } from "@/lib/utils";

export function ChatHeader({ title, sessionId }: { title: string; sessionId?: string }) {
  const health = useHealth();

  return (
    <div className="flex min-h-[52px] items-center gap-3 border-b border-border px-4.5 py-2.5 sm:px-6">
      <div className="min-w-0 flex-1">
        <div className="truncate font-heading text-[15px] font-bold text-foreground">{title}</div>
      </div>

      <div className="hidden shrink-0 items-center gap-3.5 sm:flex">
        {sessionId && (
          <span className="font-mono text-[11px] text-muted-foreground">session {sessionId.slice(0, 8)}</span>
        )}
        <span
          className="flex items-center gap-1.5 border border-border px-2 py-1 text-[11.5px] text-muted-foreground"
          title={health.healthy ? "Backend reachable, providers configured" : health.data?.detail ?? undefined}
        >
          <span
            className={cn(
              "size-1.5 shrink-0 rounded-full",
              health.healthy ? "animate-pulse bg-success" : "bg-destructive"
            )}
          />
          ollama · chroma
        </span>
      </div>
    </div>
  );
}
