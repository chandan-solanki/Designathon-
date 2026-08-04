import { AlertTriangleIcon, LockIcon, RefreshCwIcon, WifiOffIcon } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { classifyError, type ErrorKind } from "@/lib/error-utils";
import { cn } from "@/lib/utils";

const KIND_ICON: Record<ErrorKind, LucideIcon> = {
  network: WifiOffIcon,
  auth: LockIcon,
  server: AlertTriangleIcon,
  generic: AlertTriangleIcon,
};

export function ErrorState({
  error,
  title,
  message,
  onRetry,
  className,
}: {
  error?: unknown;
  title?: string;
  message?: string;
  onRetry?: () => void;
  className?: string;
}) {
  const info = error !== undefined ? classifyError(error) : undefined;
  const Icon = KIND_ICON[info?.kind ?? "generic"];

  return (
    <div
      className={cn(
        "flex flex-col items-center gap-3 rounded-xl border border-dashed border-destructive/30 bg-destructive/5 px-6 py-10 text-center",
        className
      )}
    >
      <div className="flex size-11 items-center justify-center rounded-full bg-destructive/10">
        <Icon className="size-5 text-destructive" />
      </div>
      <div className="max-w-sm">
        <p className="text-sm font-medium text-foreground">{title ?? info?.title ?? "Something went wrong"}</p>
        <p className="mt-1 text-sm text-muted-foreground">
          {message ?? info?.message ?? "Please try again."}
        </p>
      </div>
      {onRetry && (
        <Button onClick={onRetry} size="sm" variant="outline" className="mt-1">
          <RefreshCwIcon />
          Retry
        </Button>
      )}
    </div>
  );
}
