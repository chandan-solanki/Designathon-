"use client";

import { formatDistanceToNow } from "date-fns";
import { m } from "framer-motion";
import { CopyIcon, DownloadIcon, MoreHorizontalIcon, PencilIcon, PinIcon, PinOffIcon, Trash2Icon } from "lucide-react";
import Link from "next/link";
import { memo, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { DURATION, EASE_OUT } from "@/lib/motion";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import type { ConversationListItem } from "@/lib/conversation-overlay";
import type { ExportFormat } from "@/lib/conversation-export";
import { cn } from "@/lib/utils";

export const ConversationRow = memo(function ConversationRow({
  item,
  active,
  onNavigate,
  onPrefetch,
  onRename,
  onTogglePin,
  onDuplicate,
  onExport,
  onDelete,
}: {
  item: ConversationListItem;
  active: boolean;
  onNavigate?: () => void;
  onPrefetch: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onTogglePin: (item: ConversationListItem) => void;
  onDuplicate: (item: ConversationListItem) => void;
  onExport: (item: ConversationListItem, format: ExportFormat) => void;
  onDelete: (item: ConversationListItem) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(item.title || "");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (editing) inputRef.current?.focus();
  }, [editing]);

  function startRename() {
    setDraft(item.title || "");
    setEditing(true);
  }

  function commit() {
    setEditing(false);
    const trimmed = draft.trim();
    if (trimmed && trimmed !== item.title) onRename(item.id, trimmed);
  }

  if (editing) {
    return (
      <div className="px-1 py-0.5" data-conversation-row>
        <Input
          ref={inputRef}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => {
            if (e.key === "Enter") commit();
            if (e.key === "Escape") setEditing(false);
          }}
          className="h-8 text-sm"
        />
      </div>
    );
  }

  return (
    <div
      data-conversation-row
      className={cn(
        "group/row relative flex items-center gap-1 rounded-lg pr-1 transition-colors",
        active ? "bg-primary/10 text-primary" : "text-sidebar-foreground/85 hover:bg-sidebar-accent"
      )}
      onMouseEnter={() => onPrefetch(item.id)}
      onFocus={() => onPrefetch(item.id)}
    >
      {/* Not a layoutId shared element on purpose — this list is sometimes
          virtualized (react-virtual, see layout/sidebar.tsx), and a
          cross-row shared-layout animation would fight react-virtual's own
          absolute translateY positioning as rows recycle. Each row instead
          reacts to its own `active` flag flipping, which is safe under
          virtualization since it never depends on another row's position. */}
      <m.span
        aria-hidden
        className="absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-primary"
        initial={false}
        animate={{ opacity: active ? 1 : 0, scaleY: active ? 1 : 0.4 }}
        transition={{ duration: DURATION.fast, ease: EASE_OUT }}
      />
      <Link href={`/chat/${item.id}`} onClick={onNavigate} className="flex min-w-0 flex-1 flex-col gap-0.5 px-3 py-2 text-sm">
        <span className="flex items-center gap-1.5 truncate font-medium">
          {item.pinned && <PinIcon className="size-3 shrink-0 fill-current" />}
          <span className="truncate">{item.title || "Untitled conversation"}</span>
        </span>
        <span className="text-xs text-muted-foreground">
          {formatDistanceToNow(new Date(item.updatedAt), { addSuffix: true })}
          {item.isLocal && " · local copy"}
        </span>
      </Link>

      <DropdownMenu>
        <DropdownMenuTrigger
          render={
            <Button
              variant="ghost"
              size="icon-xs"
              aria-label="Conversation actions"
              className="shrink-0 opacity-0 focus-visible:opacity-100 group-hover/row:opacity-100 data-[popup-open]:opacity-100"
            />
          }
        >
          <MoreHorizontalIcon className="size-3.5" />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuItem onClick={startRename}>
            <PencilIcon />
            Rename
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => onTogglePin(item)}>
            {item.pinned ? <PinOffIcon /> : <PinIcon />}
            {item.pinned ? "Unpin" : "Pin"}
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => onDuplicate(item)}>
            <CopyIcon />
            Duplicate
          </DropdownMenuItem>
          <DropdownMenuSub>
            <DropdownMenuSubTrigger>
              <DownloadIcon />
              Export
            </DropdownMenuSubTrigger>
            <DropdownMenuSubContent>
              <DropdownMenuItem onClick={() => onExport(item, "markdown")}>Markdown</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onExport(item, "pdf")}>PDF</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onExport(item, "json")}>JSON</DropdownMenuItem>
            </DropdownMenuSubContent>
          </DropdownMenuSub>
          <DropdownMenuItem variant="destructive" onClick={() => onDelete(item)}>
            <Trash2Icon />
            Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
});
