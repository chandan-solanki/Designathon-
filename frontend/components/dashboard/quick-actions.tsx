import { MessageSquarePlusIcon, SearchIcon, UploadCloudIcon } from "lucide-react";
import Link from "next/link";
import type { LucideIcon } from "lucide-react";

const ACTIONS: { href: string; label: string; icon: LucideIcon }[] = [
  { href: "/chat", label: "New chat", icon: MessageSquarePlusIcon },
  { href: "/documents?upload=1", label: "Upload document", icon: UploadCloudIcon },
  { href: "/search", label: "Run search", icon: SearchIcon },
];

export function QuickActions() {
  return (
    <div className="flex flex-col gap-2">
      {ACTIONS.map(({ href, label, icon: Icon }) => (
        <Link
          key={href}
          href={href}
          className="flex items-center gap-3 rounded-lg border border-border p-3 text-sm font-medium text-foreground transition-colors hover:border-primary/40 hover:bg-primary/5"
        >
          <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
            <Icon className="size-4" />
          </div>
          {label}
        </Link>
      ))}
    </div>
  );
}
