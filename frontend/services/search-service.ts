import { apiClient } from "@/lib/api-client";
import type { SearchResponse } from "@/types/search";

export async function runSearch(query: string, topK?: number): Promise<SearchResponse> {
  const { data } = await apiClient.post<SearchResponse>("/search", {
    query,
    top_k: topK,
  });
  return data;
}
