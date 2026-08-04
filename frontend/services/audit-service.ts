import { apiClient } from "@/lib/api-client";
import type { AuditEntry } from "@/types/audit";

export async function listAuditLog(params: { userId?: string; limit?: number }): Promise<AuditEntry[]> {
  const { data } = await apiClient.get<AuditEntry[]>("/admin/audit-log", {
    params: {
      user_id: params.userId || undefined,
      limit: params.limit,
    },
  });
  return data;
}
