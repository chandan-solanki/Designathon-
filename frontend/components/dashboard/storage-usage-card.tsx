import { useMemo } from "react";

import { getDocumentSize } from "@/lib/document-size-cache";
import { formatBytes } from "@/lib/format";
import type { DocumentSummary } from "@/types/document";

// The backend never returns a file size (see document-size-cache.ts) — sizes
// are only known for documents uploaded from this browser, so this is a
// partial total, disclosed as such rather than presented as exact.
export function StorageUsageCard({ documents }: { documents: DocumentSummary[] }) {
  const { totalBytes, knownCount } = useMemo(() => {
    let total = 0;
    let known = 0;
    for (const doc of documents) {
      const size = getDocumentSize(doc.id);
      if (size != null) {
        total += size;
        known += 1;
      }
    }
    return { totalBytes: total, knownCount: known };
  }, [documents]);

  if (documents.length === 0) {
    return <p className="py-6 text-center text-sm text-muted-foreground">No documents uploaded yet.</p>;
  }

  return (
    <div className="flex flex-col gap-1">
      <span className="font-heading text-2xl font-semibold text-foreground">{formatBytes(totalBytes)}</span>
      <span className="text-xs text-muted-foreground">
        Known for {knownCount} of {documents.length} document{documents.length === 1 ? "" : "s"} · sizes are only
        tracked for files uploaded from this browser
      </span>
    </div>
  );
}
