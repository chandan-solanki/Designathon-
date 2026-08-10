"use client";

import { m } from "framer-motion";
import Link from "next/link";
import { memo } from "react";

import { Button } from "@/components/ui/button";
import { DURATION, EASE_OUT } from "@/lib/motion";

/** Documents feeding an index — drawn from theme tokens so it works on both
 *  grounds without a second asset, and inline so it costs no request. */
function IngestionIllustration() {
  return (
    <svg
      viewBox="0 0 220 132"
      fill="none"
      className="h-32 w-auto"
      role="img"
      aria-label="Documents flowing into a searchable index"
    >
      <defs>
        <linearGradient id="kb-empty-fade" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="var(--chart-1)" stopOpacity="0.35" />
          <stop offset="100%" stopColor="var(--chart-1)" stopOpacity="0.05" />
        </linearGradient>
      </defs>

      {/* Source documents */}
      {[0, 1, 2].map((i) => (
        <g key={i} transform={`translate(${8 + i * 14}, ${30 + i * 8})`} opacity={0.35 + i * 0.3}>
          <rect width="42" height="54" rx="6" fill="var(--card)" stroke="var(--border)" strokeWidth="1.5" />
          <path
            d="M10 16h22M10 24h22M10 32h14"
            stroke="var(--muted-foreground)"
            strokeWidth="1.5"
            strokeLinecap="round"
            opacity="0.6"
          />
        </g>
      ))}

      {/* Pipeline */}
      <path
        d="M84 62h44"
        stroke="url(#kb-empty-fade)"
        strokeWidth="10"
        strokeLinecap="round"
      />
      <path d="M118 62h10" stroke="var(--chart-1)" strokeWidth="2" strokeLinecap="round" opacity="0.7" />
      <path
        d="m124 57 6 5-6 5"
        stroke="var(--chart-1)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Index grid */}
      <rect
        x="140"
        y="26"
        width="72"
        height="72"
        rx="14"
        fill="var(--card)"
        stroke="var(--border)"
        strokeWidth="1.5"
      />
      {[0, 1, 2].map((row) =>
        [0, 1, 2].map((col) => (
          <rect
            key={`${row}-${col}`}
            x={154 + col * 16}
            y={40 + row * 16}
            width="10"
            height="10"
            rx="3"
            fill="var(--chart-1)"
            opacity={0.15 + ((row + col) % 3) * 0.2}
          />
        ))
      )}
    </svg>
  );
}

export const DashboardEmptyState = memo(function DashboardEmptyState() {
  return (
    <m.section
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: DURATION.base, ease: EASE_OUT }}
      className="flex flex-col items-center gap-5 rounded-2xl bg-card px-6 py-14 text-center ring-1 ring-foreground/8 dark:ring-foreground/12"
    >
      <IngestionIllustration />
      <div className="flex max-w-md flex-col gap-2">
        <h2 className="font-heading text-section text-foreground">Your knowledge base is empty</h2>
        <p className="text-sm text-muted-foreground">
          Upload a PDF or Word document and tag it with the groups allowed to read it. Once it reaches{" "}
          <span className="font-medium text-foreground">indexed</span>, answers and analytics start appearing here.
        </p>
      </div>
      <div className="flex flex-wrap items-center justify-center gap-2">
        <Button render={<Link href="/documents?upload=1" />} nativeButton={false} size="lg">
          Upload your first document
        </Button>
        <Button render={<Link href="/documents" />} nativeButton={false} size="lg" variant="outline">
          Manage documents
        </Button>
      </div>
    </m.section>
  );
});
