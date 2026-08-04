import { CheckCircle2Icon, CircleAlertIcon, Loader2Icon, UploadIcon } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { DocumentStatus } from "@/types/document";

const STATUS_CONFIG: Record<
  DocumentStatus,
  { label: string; className: string; icon: typeof CheckCircle2Icon; spin?: boolean }
> = {
  uploaded: { label: "Uploaded", className: "bg-muted text-muted-foreground", icon: UploadIcon },
  parsing: { label: "Parsing", className: "bg-warning/15 text-warning", icon: Loader2Icon, spin: true },
  chunking: { label: "Chunking", className: "bg-warning/15 text-warning", icon: Loader2Icon, spin: true },
  embedding: { label: "Embedding", className: "bg-warning/15 text-warning", icon: Loader2Icon, spin: true },
  indexed: { label: "Indexed", className: "bg-success/15 text-success", icon: CheckCircle2Icon },
  failed: { label: "Failed", className: "bg-destructive/10 text-destructive", icon: CircleAlertIcon },
};

export function DocumentStatusBadge({ status }: { status: DocumentStatus }) {
  const config = STATUS_CONFIG[status];
  const Icon = config.icon;
  return (
    <Badge variant="ghost" className={cn("gap-1", config.className)}>
      <Icon className={cn("size-3", config.spin && "animate-spin")} />
      {config.label}
    </Badge>
  );
}
