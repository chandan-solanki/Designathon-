"use client";

import { m } from "framer-motion";
import {
  ArrowUpRightIcon,
  DatabaseIcon,
  MessageSquarePlusIcon,
  ScrollTextIcon,
  SearchIcon,
  UploadCloudIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { memo } from "react";

import { DURATION, EASE_OUT, staggerContainer, staggerItem } from "@/lib/motion";

const ACTIONS: { href: string; title: string; description: string; icon: LucideIcon }[] = [
  {
    href: "/documents?upload=1",
    title: "Upload documents",
    description: "Add PDFs or Word files with access tags",
    icon: UploadCloudIcon,
  },
  {
    href: "/chat",
    title: "Open chat",
    description: "Ask a question and get cited answers",
    icon: MessageSquarePlusIcon,
  },
  {
    href: "/search",
    title: "Search documents",
    description: "Inspect raw retrieval and relevance scores",
    icon: SearchIcon,
  },
  {
    href: "/audit-log",
    title: "View audit logs",
    description: "Every query, with the chunks it retrieved",
    icon: ScrollTextIcon,
  },
  {
    href: "/documents",
    title: "Manage knowledge base",
    description: "Review status, reindex or remove documents",
    icon: DatabaseIcon,
  },
];

// Two-up even on the narrowest screen: five full-width cards would push every
// metric below two screenfuls of navigation.
export const QuickActions = memo(function QuickActions() {
  return (
    <m.nav
      aria-label="Quick actions"
      variants={staggerContainer}
      initial="hidden"
      animate="visible"
      className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-5"
    >
      {ACTIONS.map(({ href, title, description, icon: Icon }) => (
        <m.div key={href} variants={staggerItem}>
          <m.div
            whileHover={{ y: -2 }}
            transition={{ duration: DURATION.fast, ease: EASE_OUT }}
            className="h-full"
          >
            <Link
              href={href}
              className="group flex h-full flex-col gap-2.5 rounded-2xl bg-card p-4 ring-1 ring-foreground/8 transition-shadow duration-200 hover:shadow-[0_1px_2px_rgba(0,0,0,0.04),0_8px_24px_-8px_rgba(0,0,0,0.12)] focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none dark:ring-foreground/12 dark:hover:shadow-[0_1px_2px_rgba(0,0,0,0.3),0_8px_24px_-8px_rgba(0,0,0,0.5)]"
            >
              <div className="flex items-start justify-between gap-2">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/8 text-primary transition-colors duration-200 group-hover:bg-primary/14">
                  <Icon className="size-4.5" aria-hidden="true" />
                </span>
                <ArrowUpRightIcon
                  className="size-4 shrink-0 text-muted-foreground/50 transition-all duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-primary"
                  aria-hidden="true"
                />
              </div>
              <div className="flex flex-col gap-0.5">
                <span className="text-sm font-medium text-foreground">{title}</span>
                <span className="text-label-sm leading-snug text-muted-foreground">{description}</span>
              </div>
            </Link>
          </m.div>
        </m.div>
      ))}
    </m.nav>
  );
});
