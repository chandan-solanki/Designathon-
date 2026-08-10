"use client";

import { formatDistanceToNow } from "date-fns";
import { CloudIcon, LaptopIcon, RefreshCwIcon } from "lucide-react";
import { memo, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";
import { getEnvironmentLabel, getProviderProfile } from "@/lib/provider-profile";
import { cn } from "@/lib/utils";

export type SystemStatus = "operational" | "degraded" | "offline" | "unknown";

const STATUS_COPY: Record<SystemStatus, { label: string; dot: string; text: string }> = {
  operational: { label: "All systems operational", dot: "bg-success", text: "text-success" },
  degraded: { label: "Providers not configured", dot: "bg-warning", text: "text-warning" },
  offline: { label: "Backend unreachable", dot: "bg-destructive", text: "text-destructive" },
  unknown: { label: "Checking status", dot: "bg-muted-foreground", text: "text-muted-foreground" },
};

function initialsOf(email: string): string {
  const [name = ""] = email.split("@");
  const parts = name.split(/[._-]+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return name.slice(0, 2).toUpperCase() || "?";
}

/** Re-renders once a minute so "updated 3 minutes ago" stays true without
 *  the parent refetching anything. */
function RelativeTime({ value }: { value: Date }) {
  const [, force] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => force((n) => n + 1), 60_000);
    return () => window.clearInterval(id);
  }, []);
  return (
    <time dateTime={value.toISOString()} className="tabular-nums">
      {formatDistanceToNow(value, { addSuffix: true })}
    </time>
  );
}

export const DashboardHeader = memo(function DashboardHeader({
  status,
  lastUpdated,
  onRefresh,
  isRefreshing,
}: {
  status: SystemStatus;
  lastUpdated: Date | null;
  onRefresh: () => void;
  isRefreshing: boolean;
}) {
  const { user } = useAuth();
  const profile = getProviderProfile();
  const EnvIcon = profile === "azure" ? CloudIcon : LaptopIcon;
  const copy = STATUS_COPY[status];

  return (
    <header className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-display text-foreground">Dashboard</h1>
        <p className="text-sm text-muted-foreground">
          Enterprise Retrieval-Augmented Generation Platform
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-label-sm inline-flex items-center gap-1.5 rounded-full bg-muted px-2.5 py-1 text-muted-foreground">
          <EnvIcon className="size-3.5" aria-hidden="true" />
          {getEnvironmentLabel(profile)} environment
        </span>

        <span
          className={cn(
            "text-label-sm inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-medium",
            status === "operational" && "bg-success/10",
            status === "degraded" && "bg-warning/12",
            status === "offline" && "bg-destructive/10",
            status === "unknown" && "bg-muted",
            copy.text
          )}
          role="status"
        >
          <span className="relative flex size-2" aria-hidden="true">
            {status === "operational" && (
              <span className={cn("absolute inline-flex size-2 animate-ping rounded-full opacity-60", copy.dot)} />
            )}
            <span className={cn("relative inline-flex size-2 rounded-full", copy.dot)} />
          </span>
          {copy.label}
        </span>

        {lastUpdated && (
          <span className="text-label-sm hidden text-muted-foreground sm:inline">
            Updated <RelativeTime value={lastUpdated} />
          </span>
        )}

        <Button
          variant="outline"
          size="sm"
          onClick={onRefresh}
          disabled={isRefreshing}
          aria-label="Refresh dashboard data"
        >
          <RefreshCwIcon
            className={cn("size-3.5", isRefreshing && "motion-safe:animate-spin")}
            aria-hidden="true"
          />
          Refresh
        </Button>

        {user && (
          <span
            className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-[0.7rem] font-semibold text-primary ring-1 ring-primary/15"
            title={user.email}
          >
            <span className="sr-only">Signed in as </span>
            {initialsOf(user.email)}
          </span>
        )}
      </div>
    </header>
  );
});
