"use client";

import { HistoryIcon, StarIcon, Trash2Icon } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { SearchHistoryEntry } from "@/lib/search-history";

function EntryRow({
  entry,
  onRun,
  onToggleSave,
  saved,
}: {
  entry: SearchHistoryEntry;
  onRun: (entry: SearchHistoryEntry) => void;
  onToggleSave: (entry: SearchHistoryEntry) => void;
  saved: boolean;
}) {
  return (
    <div className="group/entry flex items-center gap-1">
      <button
        type="button"
        onClick={() => onRun(entry)}
        className="min-w-0 flex-1 cursor-pointer truncate rounded-md px-2 py-1 text-left text-sm text-foreground transition-colors hover:bg-muted"
      >
        {entry.query}
      </button>
      <Button
        type="button"
        variant="ghost"
        size="icon-xs"
        aria-label={saved ? "Remove from saved searches" : "Save search"}
        onClick={() => onToggleSave(entry)}
        className={saved ? "text-primary opacity-100" : "text-muted-foreground opacity-0 group-hover/entry:opacity-100"}
      >
        <StarIcon className={saved ? "fill-current" : undefined} />
      </Button>
    </div>
  );
}

export function SearchHistoryPanel({
  recent,
  saved,
  onRun,
  onToggleSave,
  onClearRecent,
}: {
  recent: SearchHistoryEntry[];
  saved: SearchHistoryEntry[];
  onRun: (entry: SearchHistoryEntry) => void;
  onToggleSave: (entry: SearchHistoryEntry) => void;
  onClearRecent: () => void;
}) {
  const savedQueries = new Set(saved.map((s) => s.query));

  if (recent.length === 0 && saved.length === 0) return null;

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-border p-3">
      {saved.length > 0 && (
        <div>
          <div className="mb-1 flex items-center gap-1.5 px-2 font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">
            <StarIcon className="size-3" />
            Saved searches
          </div>
          <div className="flex flex-col gap-0.5">
            {saved.map((entry) => (
              <EntryRow key={entry.query} entry={entry} onRun={onRun} onToggleSave={onToggleSave} saved />
            ))}
          </div>
        </div>
      )}

      {recent.length > 0 && (
        <div>
          <div className="mb-1 flex items-center justify-between px-2">
            <div className="flex items-center gap-1.5 font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">
              <HistoryIcon className="size-3" />
              Recent searches
            </div>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={onClearRecent}
              className="h-auto gap-1 p-0 text-xs text-muted-foreground hover:bg-transparent hover:text-foreground"
            >
              <Trash2Icon className="size-3" />
              Clear
            </Button>
          </div>
          <div className="flex flex-col gap-0.5">
            {recent.map((entry) => (
              <EntryRow
                key={entry.query}
                entry={entry}
                onRun={onRun}
                onToggleSave={onToggleSave}
                saved={savedQueries.has(entry.query)}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
