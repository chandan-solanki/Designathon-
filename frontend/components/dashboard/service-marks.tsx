import type { CapabilityKey } from "@/lib/provider-profile";

// Original geometric marks, one per capability — deliberately NOT Microsoft's
// official Azure product icons. Those are trademarked artwork distributed
// under their own terms and may not be redrawn or restyled, so this file uses
// abstract shapes instead and lets the service *name* do the identifying,
// which is ordinary nominative use. Each mark is tinted by the panel via
// `currentColor`.

type MarkProps = { className?: string };

function Frame({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  );
}

/** Generation — a four-point spark inside a bounding hex. */
function GenerationMark({ className }: MarkProps) {
  return (
    <Frame className={className}>
      <path d="M12 2.6 20 7v10l-8 4.4L4 17V7z" opacity="0.35" />
      <path d="M12 8.2 13.3 11l2.8 1-2.8 1L12 15.8 10.7 13 7.9 12l2.8-1z" fill="currentColor" stroke="none" />
    </Frame>
  );
}

/** Retrieval — a lens over an index grid. */
function RetrievalMark({ className }: MarkProps) {
  return (
    <Frame className={className}>
      <path d="M4 5.5h6M4 9.5h6M4 13.5h4" opacity="0.4" />
      <circle cx="14.5" cy="12" r="4.5" />
      <path d="m18 15.5 3 3" />
    </Frame>
  );
}

/** Storage — stacked object layers. */
function StorageMark({ className }: MarkProps) {
  return (
    <Frame className={className}>
      <path d="m12 3 8 4.2-8 4.2-8-4.2z" />
      <path d="m4 12 8 4.2 8-4.2" opacity="0.55" />
      <path d="m4 16.6 8 4.2 8-4.2" opacity="0.3" />
    </Frame>
  );
}

/** Metadata — a partitioned document store. */
function MetadataMark({ className }: MarkProps) {
  return (
    <Frame className={className}>
      <ellipse cx="12" cy="6.2" rx="7" ry="3.2" />
      <path d="M5 6.2v11.6c0 1.77 3.13 3.2 7 3.2s7-1.43 7-3.2V6.2" />
      <path d="M5 12c0 1.77 3.13 3.2 7 3.2s7-1.43 7-3.2" opacity="0.45" />
    </Frame>
  );
}

/** Parsing — a page with a scan sweep. */
function ParsingMark({ className }: MarkProps) {
  return (
    <Frame className={className}>
      <path d="M6.5 3h7L18 7.5V21H6.5z" opacity="0.55" />
      <path d="M13.5 3v4.5H18" opacity="0.55" />
      <path d="M3.5 12.4h17" />
      <path d="M9.5 16.2h5" opacity="0.4" />
    </Frame>
  );
}

/** Identity — a shield enclosing a claim. */
function IdentityMark({ className }: MarkProps) {
  return (
    <Frame className={className}>
      <path d="M12 2.8 19 5.6v6c0 4.4-2.9 8-7 9.6-4.1-1.6-7-5.2-7-9.6v-6z" />
      <circle cx="12" cy="10.6" r="2.1" fill="currentColor" stroke="none" />
      <path d="M8.4 16.4c.8-1.6 2.1-2.4 3.6-2.4s2.8.8 3.6 2.4" />
    </Frame>
  );
}

export const SERVICE_MARKS: Record<CapabilityKey, (props: MarkProps) => React.JSX.Element> = {
  generation: GenerationMark,
  retrieval: RetrievalMark,
  storage: StorageMark,
  metadata: MetadataMark,
  parsing: ParsingMark,
  identity: IdentityMark,
};

/** Chart-palette tints, one per capability, stable across renders. */
export const SERVICE_TINTS: Record<CapabilityKey, string> = {
  generation: "var(--chart-1)",
  retrieval: "var(--chart-3)",
  storage: "var(--chart-4)",
  metadata: "var(--chart-5)",
  parsing: "var(--chart-2)",
  identity: "var(--chart-1)",
};
