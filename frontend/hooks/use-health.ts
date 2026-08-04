"use client";

import { useQuery } from "@tanstack/react-query";

import { getHealth } from "@/services/health-service";

const HEALTH_POLL_INTERVAL_MS = 20_000;

// retry: 0 so an unreachable backend is reported quickly rather than after
// the query client's default retry delay; this only powers ambient status
// (banner, chat header pill), never gates a real user action.
export function useHealth() {
  const query = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    retry: 0,
    refetchInterval: HEALTH_POLL_INTERVAL_MS,
    refetchOnWindowFocus: true,
  });

  const reachable = query.isSuccess;
  const providersConfigured = query.data?.providers_configured ?? false;

  return {
    ...query,
    reachable,
    healthy: reachable && providersConfigured,
  };
}
