import { apiClient } from "@/lib/api-client";
import type { DevLoginResponse } from "@/types/auth";

export async function devLogin(email: string): Promise<DevLoginResponse> {
  const { data } = await apiClient.post<DevLoginResponse>("/auth/dev-login", { email });
  return data;
}
