import { apiClient } from "@/lib/api-client";

export interface HealthResponse {
  status: string;
  providers_configured: boolean;
  detail: string | null;
}

export async function getHealth(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>("/health");
  return data;
}
