import type { LucideIcon } from "lucide-react";

import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export function StatCard({
  label,
  value,
  icon: Icon,
  isLoading,
}: {
  label: string;
  value: number | string;
  icon: LucideIcon;
  isLoading?: boolean;
}) {
  return (
    <Card className="flex-row items-center gap-4 p-4">
      <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
        <Icon className="size-5" />
      </div>
      <div className="flex flex-col gap-0.5">
        <span className="text-xs text-muted-foreground">{label}</span>
        {isLoading ? (
          <Skeleton className="h-6 w-12" />
        ) : (
          <span className="font-heading text-xl font-semibold text-foreground">{value}</span>
        )}
      </div>
    </Card>
  );
}
