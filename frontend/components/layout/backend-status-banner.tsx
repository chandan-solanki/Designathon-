"use client";

import { AlertTriangleIcon, RefreshCwIcon, WifiOffIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useHealth } from "@/hooks/use-health";
import { cn } from "@/lib/utils";

export function BackendStatusBanner() {
  const health = useHealth();

  // No verdict yet (first poll still in flight) — don't flash a warning on
  // a perfectly healthy cold start.
  if (health.isPending) return null;

  if (health.isError) {
    return (
      <Row tone="destructive" icon={WifiOffIcon}>
        <span>Can&apos;t reach the backend — some features won&apos;t work until it&apos;s back.</span>
        <Button size="xs" variant="outline" onClick={() => health.refetch()} className="ml-auto shrink-0">
          <RefreshCwIcon />
          Retry
        </Button>
      </Row>
    );
  }

  if (!health.data?.providers_configured) {
    return (
      <Row tone="warning" icon={AlertTriangleIcon}>
        <span>
          Backend providers aren&apos;t fully configured{health.data?.detail ? ` — ${health.data.detail}` : ""}.
        </span>
      </Row>
    );
  }

  return null;
}

function Row({
  tone,
  icon: Icon,
  children,
}: {
  tone: "destructive" | "warning";
  icon: typeof AlertTriangleIcon;
  children: React.ReactNode;
}) {
  return (
    <div
      role="status"
      className={cn(
        "flex items-center gap-2.5 border-b px-4 py-2 text-[13px] sm:px-6",
        tone === "destructive"
          ? "border-destructive/20 bg-destructive/10 text-destructive"
          : "border-warning/20 bg-warning/10 text-warning"
      )}
    >
      <Icon className="size-4 shrink-0" />
      {children}
    </div>
  );
}
