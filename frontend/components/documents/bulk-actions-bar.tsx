"use client";

import { RefreshCwIcon, Trash2Icon, XIcon } from "lucide-react";

import { Button } from "@/components/ui/button";

export function BulkActionsBar({
  count,
  onClear,
  onReindex,
  onDelete,
  isBusy,
}: {
  count: number;
  onClear: () => void;
  onReindex: () => void;
  onDelete: () => void;
  isBusy: boolean;
}) {
  if (count === 0) return null;

  return (
    <div className="flex items-center gap-3 rounded-xl border border-primary/30 bg-primary/5 px-4 py-2.5">
      <span className="text-sm font-medium text-foreground">
        {count} document{count === 1 ? "" : "s"} selected
      </span>
      <div className="ml-auto flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={onReindex} disabled={isBusy}>
          <RefreshCwIcon />
          Reindex selected
        </Button>
        <Button variant="destructive" size="sm" onClick={onDelete} disabled={isBusy}>
          <Trash2Icon />
          Delete selected
        </Button>
        <Button variant="ghost" size="icon-sm" aria-label="Clear selection" onClick={onClear} disabled={isBusy}>
          <XIcon />
        </Button>
      </div>
    </div>
  );
}
