"use client";

import { m } from "framer-motion";
import {
  FileTextIcon,
  LayoutDashboardIcon,
  MessageSquarePlusIcon,
  MessageSquareIcon,
  ScrollTextIcon,
  SearchIcon,
  Settings2Icon,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/use-auth";
import { useChatSessions } from "@/hooks/use-chat-sessions";
import { mergeConversationList } from "@/lib/conversation-overlay";
import { DURATION, EASE_OUT } from "@/lib/motion";
import { cn } from "@/lib/utils";
import { isAdmin } from "@/types/auth";

interface PaletteAction {
  id: string;
  label: string;
  hint?: string;
  icon: typeof LayoutDashboardIcon;
  run: () => void;
}

// Self-contained Ctrl/Cmd+K palette: owns its own open state and shortcut
// listener rather than routing through use-keyboard-shortcuts.ts, so it has
// no cross-component coordination to get wrong. Built on the existing
// Dialog primitive (base-ui) purely for its focus-trap + Escape-to-close +
// portal/overlay behavior — the list below is plain, hand-rolled arrow-key
// navigation, since there's no dedicated "Command" primitive in this UI kit.
export function CommandPalette() {
  const router = useRouter();
  const { user, isAuthenticated } = useAuth();
  const { data: sessions } = useChatSessions();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    if (!isAuthenticated) return;
    function handleKeyDown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((prev) => !prev);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isAuthenticated]);

  useEffect(() => {
    if (!open) {
      setQuery("");
      setActiveIndex(0);
    }
  }, [open]);

  const navActions: PaletteAction[] = useMemo(() => {
    const items: PaletteAction[] = [
      { id: "nav-chat", label: "Chat", icon: MessageSquareIcon, run: () => router.push("/chat") },
      { id: "new-chat", label: "New chat", icon: MessageSquarePlusIcon, run: () => router.push("/chat") },
      { id: "nav-search", label: "Search", icon: SearchIcon, run: () => router.push("/search") },
      { id: "nav-settings", label: "Settings", icon: Settings2Icon, run: () => router.push("/settings") },
    ];
    if (isAdmin(user)) {
      items.push(
        { id: "nav-dashboard", label: "Dashboard", icon: LayoutDashboardIcon, run: () => router.push("/dashboard") },
        { id: "nav-documents", label: "Documents", icon: FileTextIcon, run: () => router.push("/documents") },
        { id: "nav-audit", label: "Audit log", icon: ScrollTextIcon, run: () => router.push("/audit-log") }
      );
    }
    return items;
  }, [router, user]);

  const conversationActions: PaletteAction[] = useMemo(() => {
    if (!user || !sessions) return [];
    return mergeConversationList(sessions, user.id)
      .slice(0, 20)
      .map((item) => ({
        id: `conv-${item.id}`,
        label: item.title || "Untitled conversation",
        hint: "Conversation",
        icon: MessageSquareIcon,
        run: () => router.push(`/chat/${item.id}`),
      }));
  }, [sessions, user, router]);

  const allActions = useMemo(() => [...navActions, ...conversationActions], [navActions, conversationActions]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return allActions;
    return allActions.filter((a) => a.label.toLowerCase().includes(q));
  }, [allActions, query]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  function runAction(action: PaletteAction) {
    action.run();
    setOpen(false);
  }

  function handleKeyDown(event: React.KeyboardEvent) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((i) => Math.min(i + 1, filtered.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      const action = filtered[activeIndex];
      if (action) runAction(action);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="top-[20%] max-w-lg translate-y-0 gap-0 p-0 sm:max-w-lg" showCloseButton={false}>
        <DialogTitle className="sr-only">Command palette</DialogTitle>
        <div className="border-b border-border p-2">
          <Input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Jump to a page or conversation…"
            className="border-none shadow-none focus-visible:ring-0"
          />
        </div>
        <m.div
          key={query}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: DURATION.fast }}
          className="max-h-80 overflow-y-auto p-1.5"
        >
          {filtered.length === 0 && (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">No matches.</p>
          )}
          {filtered.map((action, i) => (
            <button
              key={action.id}
              type="button"
              onClick={() => runAction(action)}
              onMouseEnter={() => setActiveIndex(i)}
              className={cn(
                "relative flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm transition-colors",
                i === activeIndex ? "text-primary" : "text-foreground hover:bg-muted"
              )}
            >
              {i === activeIndex && (
                <m.div
                  layoutId="cmdk-active-pill"
                  className="absolute inset-0 rounded-lg bg-primary/10"
                  transition={{ duration: DURATION.fast, ease: EASE_OUT }}
                />
              )}
              <action.icon className="relative z-10 size-4 shrink-0" />
              <span className="relative z-10 min-w-0 flex-1 truncate">{action.label}</span>
              {action.hint && <span className="relative z-10 shrink-0 text-xs text-muted-foreground">{action.hint}</span>}
            </button>
          ))}
        </m.div>
      </DialogContent>
    </Dialog>
  );
}
