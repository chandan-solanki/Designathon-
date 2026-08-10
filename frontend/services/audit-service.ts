import { apiClient } from "@/lib/api-client";
import type { AuditEntry } from "@/types/audit";

/** Header set by GET /admin/audit-log carrying the unpaginated total. */
const TOTAL_COUNT_HEADER = "x-total-count";

export interface AuditLogPage {
  entries: AuditEntry[];
  /** Rows matching the filter, ignoring limit/offset. Falls back to the page
   *  length if the header is missing, so a page still renders rather than
   *  reporting a total of zero next to visible rows. */
  total: number;
}

export async function listAuditLog(params: {
  userId?: string;
  limit?: number;
  offset?: number;
}): Promise<AuditLogPage> {
  const response = await apiClient.get<AuditEntry[]>("/admin/audit-log", {
    params: {
      user_id: params.userId || undefined,
      limit: params.limit,
      offset: params.offset || undefined,
    },
  });

  const header = response.headers[TOTAL_COUNT_HEADER];
  const parsed = Number.parseInt(String(header ?? ""), 10);

  return {
    entries: response.data,
    total: Number.isFinite(parsed) ? parsed : response.data.length,
  };
}
