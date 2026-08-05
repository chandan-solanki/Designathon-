"use client";

import { useDocumentStatusNotifications } from "@/hooks/use-document-status-notifications";

// Renders nothing — see the hook's own comment for what it does and why
// it's mounted app-wide instead of scoped to the Documents page.
export function DocumentStatusWatcher() {
  useDocumentStatusNotifications();
  return null;
}
