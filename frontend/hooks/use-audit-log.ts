"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { listAuditLog } from "@/services/audit-service";

export function useAuditLog(params: { userId?: string; limit?: number }) {
  return useQuery({
    queryKey: ["audit-log", params.userId ?? null, params.limit ?? 100],
    queryFn: () => listAuditLog(params),
    // Bumping `limit` ("Load more") refetches the whole list — keep the
    // previous rows on screen while that lands instead of flashing empty.
    placeholderData: keepPreviousData,
  });
}
