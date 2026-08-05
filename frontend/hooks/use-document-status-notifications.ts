"use client";

import { useEffect, useRef } from "react";
import { toast } from "sonner";

import { useAuth } from "@/hooks/use-auth";
import { useDocuments } from "@/hooks/use-documents";
import { isAdmin } from "@/types/auth";
import type { DocumentStatus, DocumentSummary } from "@/types/document";

const TERMINAL: ReadonlySet<DocumentStatus> = new Set(["indexed", "failed"]);

// Mounted once, app-wide (app/(app)/layout.tsx), so a reindex or upload that
// finishes while the user isn't on /documents still surfaces a toast —
// upload-dialog.tsx already toasts synchronously on its own request, but
// that's a one-off per-upload success message, not something that watches
// the ongoing pipeline. This watches useDocuments()'s already-polling query
// (see hooks/use-documents.ts) and diffs consecutive snapshots. Gated to
// admins only — document management is an admin-only area of the product
// (AdminGuard on /documents and /dashboard), so non-admin users shouldn't
// pay the polling cost or see these toasts.
export function useDocumentStatusNotifications(): void {
  const { user } = useAuth();
  const { data } = useDocuments({ enabled: isAdmin(user) });
  const previousStatuses = useRef<Map<string, DocumentStatus>>(new Map());
  const initialized = useRef(false);

  useEffect(() => {
    if (!data) return;
    const previous = previousStatuses.current;

    if (!initialized.current) {
      // First observation — seed the baseline without notifying, otherwise
      // every document already-indexed at page load would toast once.
      initialized.current = true;
    } else {
      for (const doc of data as DocumentSummary[]) {
        const prevStatus = previous.get(doc.id);
        if (prevStatus && prevStatus !== doc.status && TERMINAL.has(doc.status)) {
          if (doc.status === "indexed") {
            toast.success("Document indexed", { description: doc.filename });
          } else {
            toast.error("Indexing failed", { description: doc.filename });
          }
        }
      }
    }

    previousStatuses.current = new Map(data.map((doc: DocumentSummary) => [doc.id, doc.status]));
  }, [data]);
}
