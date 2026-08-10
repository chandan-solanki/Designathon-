"use client";

import { CopyIcon, DownloadIcon, MoreHorizontalIcon, PencilIcon, PinIcon, PinOffIcon, Trash2Icon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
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
import { useAuth } from "@/hooks/use-auth";
import { useHealth } from "@/hooks/use-health";
import type { ExportFormat } from "@/lib/conversation-export";
import { exportConversation } from "@/lib/conversation-export";
import {
  createLocalFork,
  getOverlay,
  hideSession,
  isLocalSessionId,
  renameSession,
  togglePin,
  useConversationOverlayVersion,
} from "@/lib/conversation-overlay";
import { cn } from "@/lib/utils";
import type { ChatMessage } from "@/types/chat";

export function ChatHeader({
  title,
  sessionId,
  getMessages,
}: {
  title: string;
  sessionId?: string;
  getMessages: () => ChatMessage[];
}) {
  const health = useHealth();
  const router = useRouter();
  const { user } = useAuth();
  // Forces this component to re-read getOverlay() (the pin indicator) after
  // a rename/pin/delete made from anywhere else, e.g. the sidebar's own row
  // menu for this same conversation.
  useConversationOverlayVersion();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(title);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);

  const isLocal = isLocalSessionId(sessionId);
  const overlayEntry = user && sessionId ? getOverlay(user.id)[sessionId] : undefined;
  const pinned = overlayEntry?.pinned ?? false;

  function commitRename() {
    setEditing(false);
    const trimmed = draft.trim();
    if (user && sessionId && trimmed && trimmed !== title) renameSession(user.id, sessionId, trimmed);
  }

  async function handleDuplicate() {
    if (!user || !sessionId) return;
    const fork = createLocalFork(user.id, sessionId, title, getMessages());
    toast.success("Conversation duplicated", { description: fork.title });
    router.push(`/chat/${fork.id}`);
  }

  function handleExport(format: ExportFormat) {
    if (!sessionId) return;
    const filename = exportConversation(format, { id: sessionId, title }, getMessages());
    toast.success("Conversation exported", {
      description: format === "pdf" ? "Use the print dialog to save as PDF." : filename,
    });
  }

  function handleDelete() {
    if (!user || !sessionId) return;
    hideSession(user.id, sessionId);
    setConfirmDeleteOpen(false);
    router.push("/chat");
  }

  return (
    <div
      data-testid="chat-header"
      className="flex min-h-13 items-center gap-3 border-b border-border px-4.5 py-2.5 sm:px-6"
    >
      <div className="min-w-0 flex-1">
        {editing ? (
          <Input
            autoFocus
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={commitRename}
            onKeyDown={(e) => {
              if (e.key === "Enter") commitRename();
              if (e.key === "Escape") setEditing(false);
            }}
            className="h-7 max-w-xs text-[15px] font-bold"
          />
        ) : (
          <div className="flex items-center gap-1.5 truncate font-heading text-[15px] font-bold text-foreground">
            {pinned && <PinIcon className="size-3.5 shrink-0 fill-current text-muted-foreground" />}
            <span className="truncate">{title}</span>
          </div>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-2">
        {sessionId && (
          <DropdownMenu>
            <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label="Conversation actions" />}>
              <MoreHorizontalIcon className="size-4" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem
                onClick={() => {
                  setDraft(title);
                  setEditing(true);
                }}
              >
                <PencilIcon />
                Rename
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => user && togglePin(user.id, sessionId, !pinned)}>
                {pinned ? <PinOffIcon /> : <PinIcon />}
                {pinned ? "Unpin" : "Pin"}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={handleDuplicate}>
                <CopyIcon />
                Duplicate
              </DropdownMenuItem>
              <DropdownMenuSub>
                <DropdownMenuSubTrigger>
                  <DownloadIcon />
                  Export
                </DropdownMenuSubTrigger>
                <DropdownMenuSubContent>
                  <DropdownMenuItem onClick={() => handleExport("markdown")}>Markdown</DropdownMenuItem>
                  <DropdownMenuItem onClick={() => handleExport("pdf")}>PDF</DropdownMenuItem>
                  <DropdownMenuItem onClick={() => handleExport("json")}>JSON</DropdownMenuItem>
                </DropdownMenuSubContent>
              </DropdownMenuSub>
              <DropdownMenuItem variant="destructive" onClick={() => setConfirmDeleteOpen(true)}>
                <Trash2Icon />
                Delete
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}

        <div className="hidden shrink-0 items-center gap-3.5 sm:flex">
          {sessionId && !isLocal && (
            <span className="font-mono text-[11px] text-muted-foreground">session {sessionId.slice(0, 8)}</span>
          )}
          <span
            // rounded-full: this was the only square-cornered pill in the app,
            // against rounded chips everywhere else (dashboard header, badges).
            className="flex items-center gap-1.5 rounded-full border border-border px-2.5 py-1 text-[11px] text-muted-foreground"
            title={health.healthy ? "Backend reachable, providers configured" : health.data?.detail ?? undefined}
          >
            <span
              className={cn(
                "size-1.5 shrink-0 rounded-full",
                health.healthy ? "animate-pulse bg-success" : "bg-destructive"
              )}
            />
            azure openai · ai search
          </span>
        </div>
      </div>

      <AlertDialog open={confirmDeleteOpen} onOpenChange={setConfirmDeleteOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete conversation?</AlertDialogTitle>
            <AlertDialogDescription>
              This removes <strong>{title}</strong> from your conversation list on this device.
              {!isLocal && (
                <>
                  {" "}
                  It isn&apos;t deleted from the server — an admin can still see it in the audit log — but it won&apos;t
                  appear in your list again on this browser.
                </>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={handleDelete}>
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
