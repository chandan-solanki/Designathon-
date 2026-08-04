"use client";

import { useMutation } from "@tanstack/react-query";

import { runSearch } from "@/services/search-service";

export function useSearch() {
  return useMutation({
    mutationFn: ({ query, topK }: { query: string; topK?: number }) => runSearch(query, topK),
  });
}
