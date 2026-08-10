"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { listAuditLog } from "@/services/audit-service";

export function useAuditLog(params: { userId?: string; limit?: number; offset?: number }) {
  return useQuery({
    queryKey: ["audit-log", params.userId ?? null, params.limit ?? 100, params.offset ?? 0],
    queryFn: () => listAuditLog(params),
    // Paging changes the query key, so without this the table would empty out
    // and remount on every Next/Prev. Keeping the previous page on screen
    // makes the swap feel instant and stops the layout jumping.
    placeholderData: keepPreviousData,
  });
}
