"use client";

import { formatDistanceToNow } from "date-fns";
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
  SparklesIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useAuth } from "@/hooks/use-auth";
import { useChatSessions } from "@/hooks/use-chat-sessions";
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
];

const COLLAPSED_STORAGE_KEY = "sidebar-collapsed";
const SESSION_SEARCH_THRESHOLD = 6;

export function Sidebar({ mobile = false, onNavigate }: { mobile?: boolean; onNavigate?: () => void } = {}) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const { data: sessions, isLoading } = useChatSessions();
  const queryClient = useQueryClient();
  const [collapsed, setCollapsed] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  const [sessionQuery, setSessionQuery] = useState("");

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

  // Pin the conversation the user is currently viewing to the top of
  // "Recent" regardless of recency order, so navigating back into an older
  // session doesn't leave it buried in the list.
  const orderedSessions = useMemo(() => {
    const list = sessions ?? [];
    if (!activeSessionId) return list;
    const pinnedIndex = list.findIndex((s) => s.id === activeSessionId);
    if (pinnedIndex <= 0) return list;
    return [list[pinnedIndex], ...list.slice(0, pinnedIndex), ...list.slice(pinnedIndex + 1)];
  }, [sessions, activeSessionId]);

  const filteredSessions = useMemo(() => {
    const q = sessionQuery.trim().toLowerCase();
    if (!q) return orderedSessions;
    return orderedSessions.filter((s) => (s.title || "Untitled conversation").toLowerCase().includes(q));
  }, [orderedSessions, sessionQuery]);

  function prefetchDocuments() {
    queryClient.prefetchQuery({ queryKey: ["documents"], queryFn: listDocuments });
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
          <>
            <div className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
              <SparklesIcon className="size-3.5" />
            </div>
            <span className="flex-1 truncate font-heading text-[15px] font-bold">Knowledge Assistant</span>
          </>
        )}
        {!mobile && (
          <Tooltip>
            <TooltipTrigger
              render={<Button variant="ghost" size="icon-sm" onClick={() => setCollapsed((c) => !c)} />}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {collapsed ? <PanelLeftOpenIcon className="size-4" /> : <PanelLeftCloseIcon className="size-4" />}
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
            "flex items-center gap-2.5 rounded-lg text-nav-item transition-colors",
            effectiveCollapsed ? "size-9 justify-center" : "px-3 py-2",
            active
              ? "bg-primary/10 text-primary"
              : "text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
          );
          const hoverProps = prefetch === "documents" ? { onMouseEnter: prefetchDocuments, onFocus: prefetchDocuments } : {};

          if (effectiveCollapsed) {
            return (
              <Tooltip key={href}>
                <TooltipTrigger render={<Link href={href} {...hoverProps} />} className={linkClassName}>
                  <Icon className="size-4 shrink-0" />
                </TooltipTrigger>
                <TooltipContent side="right">{label}</TooltipContent>
              </Tooltip>
            );
          }

          return (
            <Link key={href} href={href} className={linkClassName} onClick={onNavigate} {...hoverProps}>
              <Icon className="size-4 shrink-0" />
              {label}
            </Link>
          );
        })}
      </nav>

      <div className="mx-3 border-t border-sidebar-border" />

      {effectiveCollapsed ? (
        <div className="flex-1" />
      ) : (
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-3 pt-3">
          <span className="px-1 pb-1.5 font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">
            Recent
          </span>

          {!isLoading && (sessions?.length ?? 0) > SESSION_SEARCH_THRESHOLD && (
            <div className="relative mb-1.5 px-1">
              <SearchIcon className="pointer-events-none absolute top-1/2 left-3.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={sessionQuery}
                onChange={(e) => setSessionQuery(e.target.value)}
                placeholder="Search conversations…"
                className="h-8 pl-7 text-xs"
              />
            </div>
          )}

          {isLoading && (
            <div className="flex flex-col gap-1.5 px-1">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          )}

          {!isLoading && sessions?.length === 0 && (
            <p className="px-1 py-3 text-xs text-muted-foreground">No conversations yet.</p>
          )}

          {!isLoading && (sessions?.length ?? 0) > 0 && filteredSessions.length === 0 && (
            <p className="px-1 py-3 text-xs text-muted-foreground">No conversations match &quot;{sessionQuery}&quot;.</p>
          )}

          <div className="flex flex-col gap-0.5">
            {filteredSessions.map((session) => (
              <Link
                key={session.id}
                href={`/chat/${session.id}`}
                onClick={onNavigate}
                className={cn(
                  "flex flex-col gap-0.5 rounded-lg px-3 py-2 text-sm transition-colors",
                  session.id === activeSessionId
                    ? "bg-primary/10 text-primary"
                    : "text-sidebar-foreground/85 hover:bg-sidebar-accent"
                )}
              >
                <span className="truncate font-medium">{session.title || "Untitled conversation"}</span>
                <span className="text-xs text-muted-foreground">
                  {formatDistanceToNow(new Date(session.updated_at), { addSuffix: true })}
                </span>
              </Link>
            ))}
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
    </aside>
  );
}
