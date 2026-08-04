"use client";

import { useQuery } from "@tanstack/react-query";

import { listAuditLog } from "@/services/audit-service";

export function useAuditLog(params: { userId?: string; limit?: number }) {
  return useQuery({
    queryKey: ["audit-log", params.userId ?? null, params.limit ?? 100],
    queryFn: () => listAuditLog(params),
  });
}
