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
import { useEffect, useState } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useAuth } from "@/hooks/use-auth";
import { useChatSessions } from "@/hooks/use-chat-sessions";
import { cn } from "@/lib/utils";
import { DEMO_PERSONAS } from "@/types/auth";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboardIcon },
  { href: "/chat", label: "Chat", icon: MessageSquareIcon },
  { href: "/documents", label: "Documents", icon: FileTextIcon },
  { href: "/search", label: "Search", icon: SearchIcon },
  { href: "/audit-log", label: "Audit log", icon: ScrollTextIcon },
] as const;

const COLLAPSED_STORAGE_KEY = "sidebar-collapsed";

export function Sidebar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const { data: sessions, isLoading } = useChatSessions();
  const [collapsed, setCollapsed] = useState(false);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    setCollapsed(localStorage.getItem(COLLAPSED_STORAGE_KEY) === "true");
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (hydrated) localStorage.setItem(COLLAPSED_STORAGE_KEY, String(collapsed));
  }, [collapsed, hydrated]);

  const activeSessionId = pathname.startsWith("/chat/") ? pathname.split("/")[2] : undefined;
  const persona = DEMO_PERSONAS.find((p) => p.email === user?.email);
  const displayName = persona?.displayName ?? user?.email ?? "";
  const initials = displayName.slice(0, 2).toUpperCase();

  return (
    <aside
      className={cn(
        "flex h-full shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-200 ease-in-out",
        collapsed ? "w-16" : "w-[272px]"
      )}
    >
      <div className={cn("flex h-14 items-center gap-2 px-4", collapsed && "justify-center px-2")}>
        {!collapsed && (
          <>
            <div className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
              <SparklesIcon className="size-3.5" />
            </div>
            <span className="flex-1 truncate font-heading text-[15px] font-bold">Knowledge Assistant</span>
          </>
        )}
        <Tooltip>
          <TooltipTrigger
            render={<Button variant="ghost" size="icon-sm" onClick={() => setCollapsed((c) => !c)} />}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeftOpenIcon className="size-4" /> : <PanelLeftCloseIcon className="size-4" />}
          </TooltipTrigger>
          <TooltipContent side="right">{collapsed ? "Expand sidebar" : "Collapse sidebar"}</TooltipContent>
        </Tooltip>
      </div>

      <div className={cn("px-3 pb-2", collapsed && "px-2")}>
        {collapsed ? (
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
          <Button render={<Link href="/chat" />} nativeButton={false} className="w-full justify-start gap-2 font-semibold">
            <PlusIcon className="size-4" />
            New chat
          </Button>
        )}
      </div>

      <nav className={cn("flex flex-col gap-0.5 px-3 pb-3", collapsed && "items-center px-2")}>
        {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
          const active = href === "/chat" ? pathname.startsWith("/chat") : pathname === href;
          const linkClassName = cn(
            "flex items-center gap-2.5 rounded-lg text-[14px] font-medium transition-colors",
            collapsed ? "size-9 justify-center" : "px-3 py-2",
            active
              ? "bg-primary/10 text-primary"
              : "text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
          );

          if (collapsed) {
            return (
              <Tooltip key={href}>
                <TooltipTrigger render={<Link href={href} />} className={linkClassName}>
                  <Icon className="size-4 shrink-0" />
                </TooltipTrigger>
                <TooltipContent side="right">{label}</TooltipContent>
              </Tooltip>
            );
          }

          return (
            <Link key={href} href={href} className={linkClassName}>
              <Icon className="size-4 shrink-0" />
              {label}
            </Link>
          );
        })}
      </nav>

      <div className="mx-3 border-t border-sidebar-border" />

      {collapsed ? (
        <div className="flex-1" />
      ) : (
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-3 pt-3">
          <span className="px-1 pb-1.5 font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">
            Recent
          </span>

          {isLoading && (
            <div className="flex flex-col gap-1.5 px-1">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          )}

          {!isLoading && sessions?.length === 0 && (
            <p className="px-1 py-3 text-xs text-muted-foreground">No conversations yet.</p>
          )}

          <div className="flex flex-col gap-0.5">
            {sessions?.map((session) => (
              <Link
                key={session.id}
                href={`/chat/${session.id}`}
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
            collapsed && "flex-col gap-2 px-2"
          )}
        >
          <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-medium text-muted-foreground">
            {initials}
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium text-sidebar-foreground">{displayName}</div>
              <div className="truncate text-xs text-muted-foreground">{user.email}</div>
            </div>
          )}
          {!collapsed && <ThemeToggle />}
          {collapsed ? (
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
