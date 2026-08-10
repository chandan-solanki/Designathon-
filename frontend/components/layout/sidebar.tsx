"use client";

import { useVirtualizer } from "@tanstack/react-virtual";
import { AnimatePresence, m } from "framer-motion";
import {
  FileTextIcon,
  LayoutDashboardIcon,
  LogOutIcon,
  MessageSquareIcon,
  PanelLeftCloseIcon,
  PanelLeftOpenIcon,
  PlusIcon,
  ScrollTextIcon,
  SearchIcon,
  Settings2Icon,
  SparklesIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { DURATION, EASE_OUT } from "@/lib/motion";

import { ConversationRow } from "@/components/chat/conversation-row";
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
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useAuth } from "@/hooks/use-auth";
import { useChatSessions } from "@/hooks/use-chat-sessions";
import { getSessionMessages } from "@/services/chat-service";
import type { ExportFormat } from "@/lib/conversation-export";
import { exportConversation } from "@/lib/conversation-export";
import {
  createLocalFork,
  getLocalSession,
  hideSession,
  isLocalSessionId,
  mergeConversationList,
  renameSession,
  togglePin,
  useConversationOverlayVersion,
  type ConversationListItem,
  type ConversationSortKey,
} from "@/lib/conversation-overlay";
import { cn } from "@/lib/utils";
import { listDocuments } from "@/services/documents-service";
import { DEMO_PERSONAS, isAdmin } from "@/types/auth";

interface NavItem {
  href: string;
  label: string;
  icon: typeof LayoutDashboardIcon;
  prefetch?: "documents";
  adminOnly?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboardIcon, adminOnly: true },
  { href: "/chat", label: "Chat", icon: MessageSquareIcon },
  { href: "/documents", label: "Documents", icon: FileTextIcon, prefetch: "documents", adminOnly: true },
  { href: "/search", label: "Search", icon: SearchIcon, prefetch: "documents" },
  { href: "/audit-log", label: "Audit log", icon: ScrollTextIcon, adminOnly: true },
  { href: "/settings", label: "Settings", icon: Settings2Icon },
];

const COLLAPSED_STORAGE_KEY = "sidebar-collapsed";
const SESSION_SEARCH_THRESHOLD = 6;
const VIRTUALIZE_THRESHOLD = 40;
const ROW_HEIGHT_PX = 56;

export function Sidebar({ mobile = false, onNavigate }: { mobile?: boolean; onNavigate?: () => void } = {}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const { data: sessions, isLoading } = useChatSessions();
  const queryClient = useQueryClient();
  const [collapsed, setCollapsed] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  const [sessionQuery, setSessionQuery] = useState("");
  const [sortKey, setSortKey] = useState<ConversationSortKey>("recent");
  const overlayVersion = useConversationOverlayVersion();
  const [confirmDelete, setConfirmDelete] = useState<ConversationListItem | null>(null);
  const listParentRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (mobile) return;
    setCollapsed(localStorage.getItem(COLLAPSED_STORAGE_KEY) === "true");
    setHydrated(true);
  }, [mobile]);

  useEffect(() => {
    if (mobile || !hydrated) return;
    localStorage.setItem(COLLAPSED_STORAGE_KEY, String(collapsed));
  }, [mobile, collapsed, hydrated]);

  const effectiveCollapsed = mobile ? false : collapsed;
  const activeSessionId = pathname.startsWith("/chat/") ? pathname.split("/")[2] : undefined;
  const persona = DEMO_PERSONAS.find((p) => p.email === user?.email);
  const displayName = persona?.displayName ?? user?.email ?? "";
  const initials = displayName.slice(0, 2).toUpperCase();
  const visibleNavItems = useMemo(
    () => NAV_ITEMS.filter((item) => !item.adminOnly || isAdmin(user)),
    [user]
  );

  // The merged list already keeps pinned conversations first and the
  // requested sort order after that (see conversation-overlay.ts) — the
  // active conversation no longer needs its own separate "pin to top"
  // override the way the old plain-server-list version did.
  const mergedSessions = useMemo(
    () => (user ? mergeConversationList(sessions ?? [], user.id, sortKey) : []),
    // overlayVersion isn't read directly here — it exists purely to force a
    // recompute after a rename/pin/delete/duplicate localStorage write,
    // which mergeConversationList otherwise has no reactive way to observe.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [sessions, user, sortKey, overlayVersion]
  );

  const filteredSessions = useMemo(() => {
    const q = sessionQuery.trim().toLowerCase();
    if (!q) return mergedSessions;
    return mergedSessions.filter((s) => (s.title || "Untitled conversation").toLowerCase().includes(q));
  }, [mergedSessions, sessionQuery]);

  const shouldVirtualize = filteredSessions.length > VIRTUALIZE_THRESHOLD;
  const rowVirtualizer = useVirtualizer({
    count: filteredSessions.length,
    // Returning null below the virtualize threshold (the common case) is
    // what actually disables it — react-virtual attaches a live scroll
    // listener to whatever element this returns and re-renders on every
    // scroll tick to recompute visible rows, regardless of whether
    // shouldVirtualize's branch below even reads that output. Handing it
    // the real listParentRef unconditionally meant every scroll of a
    // normal-sized conversation list was re-rendering the whole sidebar
    // dozens of times a second for no reason.
    getScrollElement: () => (shouldVirtualize ? listParentRef.current : null),
    estimateSize: () => ROW_HEIGHT_PX,
    overscan: 8,
  });

  function prefetchDocuments() {
    queryClient.prefetchQuery({ queryKey: ["documents"], queryFn: listDocuments });
  }

  function prefetchConversation(id: string) {
    if (isLocalSessionId(id)) return;
    queryClient.prefetchQuery({ queryKey: ["chat", "sessions", id, "messages"], queryFn: () => getSessionMessages(id) });
  }

  async function loadMessages(item: ConversationListItem) {
    if (item.isLocal) return getLocalSession(user!.id, item.id)?.messages ?? [];
    return queryClient.fetchQuery({
      queryKey: ["chat", "sessions", item.id, "messages"],
      queryFn: () => getSessionMessages(item.id),
    });
  }

  function handleRename(id: string, title: string) {
    if (!user) return;
    renameSession(user.id, id, title);
  }

  function handleTogglePin(item: ConversationListItem) {
    if (!user) return;
    togglePin(user.id, item.id, !item.pinned);
  }

  async function handleDuplicate(item: ConversationListItem) {
    if (!user) return;
    try {
      const messages = await loadMessages(item);
      const fork = createLocalFork(user.id, item.id, item.title || "Untitled conversation", messages);
      toast.success("Conversation duplicated", { description: fork.title });
      router.push(`/chat/${fork.id}`);
      onNavigate?.();
    } catch {
      toast.error("Couldn't duplicate this conversation");
    }
  }

  async function handleExport(item: ConversationListItem, format: ExportFormat) {
    if (!user) return;
    try {
      const messages = await loadMessages(item);
      const filename = exportConversation(format, item, messages);
      toast.success("Conversation exported", {
        description: format === "pdf" ? "Use the print dialog to save as PDF." : filename,
      });
    } catch {
      toast.error("Couldn't export this conversation");
    }
  }

  function handleDelete(item: ConversationListItem) {
    if (!user) return;
    hideSession(user.id, item.id);
    setConfirmDelete(null);
    if (activeSessionId === item.id) router.push("/chat");
  }

  return (
    <aside
      className={cn(
        "flex h-full shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground",
        !mobile && "transition-[width] duration-200 ease-in-out",
        mobile ? "w-full" : effectiveCollapsed ? "w-16" : "w-[272px]"
      )}
    >
      <div className={cn("flex h-14 items-center gap-2 px-4", effectiveCollapsed && "justify-center px-2")}>
        {!effectiveCollapsed && (
          <m.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: DURATION.fast, ease: EASE_OUT }}
            className="flex flex-1 items-center gap-2"
          >
            <div className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
              <SparklesIcon className="size-3.5" />
            </div>
            <span className="flex-1 truncate font-heading text-[15px] font-bold">Knowledge Assistant</span>
          </m.div>
        )}
        {!mobile && (
          <Tooltip>
            <TooltipTrigger
              render={<Button variant="ghost" size="icon-sm" onClick={() => setCollapsed((c) => !c)} />}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              <AnimatePresence mode="wait" initial={false}>
                {collapsed ? (
                  <m.span
                    key="open"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: DURATION.fast }}
                    className="flex"
                  >
                    <PanelLeftOpenIcon className="size-4" />
                  </m.span>
                ) : (
                  <m.span
                    key="close"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: DURATION.fast }}
                    className="flex"
                  >
                    <PanelLeftCloseIcon className="size-4" />
                  </m.span>
                )}
              </AnimatePresence>
            </TooltipTrigger>
            <TooltipContent side="right">{collapsed ? "Expand sidebar" : "Collapse sidebar"}</TooltipContent>
          </Tooltip>
        )}
      </div>

      <div className={cn("px-3 pb-2", effectiveCollapsed && "px-2")}>
        {effectiveCollapsed ? (
          <Tooltip>
            <TooltipTrigger
              render={<Link href="/chat" />}
              className={cn(buttonVariants({ size: "icon" }), "w-full")}
            >
              <PlusIcon className="size-4" />
            </TooltipTrigger>
            <TooltipContent side="right">New chat</TooltipContent>
          </Tooltip>
        ) : (
          <Button
            render={<Link href="/chat" onClick={onNavigate} />}
            nativeButton={false}
            className="w-full justify-start gap-2 font-semibold"
          >
            <PlusIcon className="size-4" />
            New chat
          </Button>
        )}
      </div>

      <nav className={cn("flex flex-col gap-0.5 px-3 pb-3", effectiveCollapsed && "items-center px-2")}>
        {visibleNavItems.map(({ href, label, icon: Icon, prefetch }) => {
          const active = href === "/chat" ? pathname.startsWith("/chat") : pathname === href;
          const linkClassName = cn(
            "relative flex items-center gap-2.5 rounded-lg text-nav-item transition-colors",
            effectiveCollapsed ? "size-9 justify-center" : "px-3 py-2",
            active
              ? "text-primary"
              : "text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
          );
          const hoverProps = prefetch === "documents" ? { onMouseEnter: prefetchDocuments, onFocus: prefetchDocuments } : {};
          // Shared layoutId — only the currently-active item renders this,
          // so switching pages slides the same pill between rows instead of
          // an instant class-swap. visibleNavItems is small and static (not
          // virtualized), which is what makes a cross-item shared-layout
          // animation safe here.
          const indicator = active && (
            <m.div
              layoutId="nav-active-pill"
              className="absolute inset-0 rounded-lg bg-primary/10"
              transition={{ duration: DURATION.base, ease: EASE_OUT }}
            />
          );

          if (effectiveCollapsed) {
            return (
              <Tooltip key={href}>
                <TooltipTrigger render={<Link href={href} {...hoverProps} />} className={linkClassName}>
                  {indicator}
                  <Icon className="relative z-10 size-4 shrink-0" />
                </TooltipTrigger>
                <TooltipContent side="right">{label}</TooltipContent>
              </Tooltip>
            );
          }

          return (
            <Link key={href} href={href} className={linkClassName} onClick={onNavigate} {...hoverProps}>
              {indicator}
              <Icon className="relative z-10 size-4 shrink-0" />
              <span className="relative z-10">{label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="mx-3 border-t border-sidebar-border" />

      {effectiveCollapsed ? (
        <div className="flex-1" />
      ) : (
        <div className="flex min-h-0 flex-1 flex-col pt-3">
          <div className="flex items-center justify-between px-4 pb-1.5">
            <span className="font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">Recent</span>
            {!isLoading && (sessions?.length ?? 0) > SESSION_SEARCH_THRESHOLD && (
              <Select value={sortKey} onValueChange={(v) => v && setSortKey(v as ConversationSortKey)}>
                <SelectTrigger className="h-6 w-auto gap-1 border-none bg-transparent px-1.5 text-[10px] text-muted-foreground shadow-none hover:bg-sidebar-accent">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent align="end">
                  <SelectItem value="recent">Recent</SelectItem>
                  <SelectItem value="name">Name</SelectItem>
                </SelectContent>
              </Select>
            )}
          </div>

          {!isLoading && (sessions?.length ?? 0) > SESSION_SEARCH_THRESHOLD && (
            <div className="relative mb-1.5 px-4">
              {/* This container has px-4 (16px) so the search box's edges
                  line up with the "Recent" label above it — the icon is
                  absolutely positioned, so it's measured from the
                  container's own edge, not inside that padding, and needs
                  16px (container padding) + 10px (visual inset) = 26px
                  (left-6.5) to actually land inside the Input rather than
                  sitting in the gap before it starts. */}
              <SearchIcon className="pointer-events-none absolute top-1/2 left-6.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={sessionQuery}
                onChange={(e) => setSessionQuery(e.target.value)}
                placeholder="Search conversations…"
                className="h-8 pl-7 text-xs"
              />
            </div>
          )}

          {isLoading && (
            <div className="flex flex-col gap-1.5 px-4">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          )}

          {!isLoading && mergedSessions.length === 0 && (
            <p className="px-4 py-3 text-xs text-muted-foreground">No conversations yet.</p>
          )}

          {!isLoading && mergedSessions.length > 0 && filteredSessions.length === 0 && (
            <p className="px-4 py-3 text-xs text-muted-foreground">No conversations match &quot;{sessionQuery}&quot;.</p>
          )}

          <div ref={listParentRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3">
            {shouldVirtualize ? (
              <div style={{ height: rowVirtualizer.getTotalSize(), position: "relative" }}>
                {rowVirtualizer.getVirtualItems().map((virtualRow) => {
                  const item = filteredSessions[virtualRow.index];
                  return (
                    <div
                      key={item.id}
                      style={{
                        position: "absolute",
                        top: 0,
                        left: 0,
                        width: "100%",
                        transform: `translateY(${virtualRow.start}px)`,
                      }}
                    >
                      <ConversationRow
                        item={item}
                        active={item.id === activeSessionId}
                        onNavigate={onNavigate}
                        onPrefetch={prefetchConversation}
                        onRename={handleRename}
                        onTogglePin={handleTogglePin}
                        onDuplicate={handleDuplicate}
                        onExport={handleExport}
                        onDelete={setConfirmDelete}
                      />
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="flex flex-col gap-0.5">
                {filteredSessions.map((item) => (
                  <ConversationRow
                    key={item.id}
                    item={item}
                    active={item.id === activeSessionId}
                    onNavigate={onNavigate}
                    onPrefetch={prefetchConversation}
                    onRename={handleRename}
                    onTogglePin={handleTogglePin}
                    onDuplicate={handleDuplicate}
                    onExport={handleExport}
                    onDelete={setConfirmDelete}
                  />
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {user && (
        <div
          className={cn(
            "flex items-center gap-2.5 border-t border-sidebar-border p-3",
            effectiveCollapsed && "flex-col gap-2 px-2"
          )}
        >
          <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-medium text-muted-foreground">
            {initials}
          </div>
          {!effectiveCollapsed && (
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium text-sidebar-foreground">{displayName}</div>
              <div className="truncate text-xs text-muted-foreground">{user.email}</div>
            </div>
          )}
          {!effectiveCollapsed && <ThemeToggle />}
          {effectiveCollapsed ? (
            <Tooltip>
              <TooltipTrigger
                render={<Button variant="outline" size="icon-sm" onClick={logout} />}
                aria-label="Sign out"
              >
                <LogOutIcon className="size-3.5" />
              </TooltipTrigger>
              <TooltipContent side="right">Sign out</TooltipContent>
            </Tooltip>
          ) : (
            <Button variant="outline" size="sm" onClick={logout} className="shrink-0">
              Sign out
            </Button>
          )}
        </div>
      )}

      <AlertDialog open={confirmDelete !== null} onOpenChange={(open) => !open && setConfirmDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete conversation?</AlertDialogTitle>
            <AlertDialogDescription>
              This removes <strong>{confirmDelete?.title || "Untitled conversation"}</strong> from your conversation
              list on this device.
              {confirmDelete && !confirmDelete.isLocal && (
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
            <AlertDialogAction variant="destructive" onClick={() => confirmDelete && handleDelete(confirmDelete)}>
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </aside>
  );
}
