"use client";

import { InfoIcon } from "lucide-react";
import { memo, useEffect, useState } from "react";

import { formatDuration } from "@/lib/dashboard-metrics";
import { getProviderProfile, getServices, type CapabilityKey } from "@/lib/provider-profile";
import { cn } from "@/lib/utils";

import { SERVICE_MARKS, SERVICE_TINTS } from "./service-marks";

export type ServiceHealth = "operational" | "not-configured" | "unreachable" | "unknown";

const HEALTH_COPY: Record<ServiceHealth, { label: string; dot: string; tone: string }> = {
  operational: { label: "Healthy", dot: "bg-success", tone: "text-success" },
  "not-configured": { label: "Not configured", dot: "bg-warning", tone: "text-warning" },
  unreachable: { label: "Unreachable", dot: "bg-destructive", tone: "text-destructive" },
  unknown: { label: "Checking", dot: "bg-muted-foreground", tone: "text-muted-foreground" },
};

/** Real round-trip of the browser's own /health request, read from the
 *  Resource Timing buffer. This is measured, not modelled — but it measures
 *  the API hop, not any individual downstream service. */
function useApiRoundTripMs(): number | null {
  const [ms, setMs] = useState<number | null>(null);

  useEffect(() => {
    if (typeof PerformanceObserver === "undefined") return;
    const observer = new PerformanceObserver((list) => {
      const health = list.getEntries().filter((entry) => entry.name.includes("/api/v1/health"));
      const last = health[health.length - 1];
      if (last) setMs(last.duration);
    });
    try {
      observer.observe({ type: "resource", buffered: true });
    } catch {
      // Resource Timing unsupported — the row simply shows no measurement.
      return;
    }
    return () => observer.disconnect();
  }, []);

  return ms;
}

export interface ServiceStatusPanelProps {
  health: ServiceHealth;
  /** Backend's own explanation when providers failed to build. */
  detail?: string | null;
  /** Observed end-to-end medians from the audit log, where a capability sits
   *  on a measured path. Anything absent renders as "not measured". */
  observedLatency: Partial<Record<CapabilityKey, number | null>>;
}

export const ServiceStatusPanel = memo(function ServiceStatusPanel({
  health,
  detail,
  observedLatency,
}: ServiceStatusPanelProps) {
  const profile = getProviderProfile();
  const services = getServices(profile);
  const apiMs = useApiRoundTripMs();

  return (
    <section
      aria-labelledby="service-status-heading"
      className="flex h-full flex-col gap-4 rounded-2xl bg-card p-5 ring-1 ring-foreground/8 dark:ring-foreground/12"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-0.5">
          <h2 id="service-status-heading" className="font-heading text-card-title text-foreground">
            Service health
          </h2>
          <p className="text-label-sm text-muted-foreground">
            {profile === "azure" ? "Azure provider set" : "Local provider set"} · declared by
            NEXT_PUBLIC_PROVIDER_PROFILE
          </p>
        </div>
        <span className="text-label-sm shrink-0 rounded-full bg-muted px-2 py-0.5 tabular-nums text-muted-foreground">
          API {apiMs === null ? "—" : formatDuration(apiMs)}
        </span>
      </div>

      {detail && health !== "operational" && (
        <p className="rounded-lg bg-warning/10 px-3 py-2 text-xs text-warning">{detail}</p>
      )}

      <ul className="flex flex-col">
        {services.map((service, index) => {
          const Mark = SERVICE_MARKS[service.key];
          const copy = HEALTH_COPY[health];
          const latency = observedLatency[service.key];

          return (
            <li
              key={service.key}
              className={cn(
                "flex items-center gap-3 py-2.5",
                index !== services.length - 1 && "border-b border-border/60"
              )}
            >
              <span
                className="flex size-8 shrink-0 items-center justify-center rounded-lg"
                style={{ color: SERVICE_TINTS[service.key], backgroundColor: `color-mix(in oklch, ${SERVICE_TINTS[service.key]}, transparent 88%)` }}
              >
                <Mark className="size-4" />
              </span>

              <div className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-sm font-medium text-foreground">{service.name}</span>
                <span className="text-label-sm truncate text-muted-foreground">{service.capability}</span>
              </div>

              <span
                className="text-label-sm hidden shrink-0 tabular-nums text-muted-foreground sm:inline"
                title={
                  latency == null
                    ? "No end-to-end measurement passes through this service"
                    : "Median end-to-end latency observed in the audit log"
                }
              >
                {latency == null ? "—" : formatDuration(latency)}
              </span>

              <span className={cn("text-label-sm flex shrink-0 items-center gap-1.5 font-medium", copy.tone)}>
                <span className={cn("size-1.5 rounded-full", copy.dot)} aria-hidden="true" />
                {copy.label}
              </span>
            </li>
          );
        })}
      </ul>

      {/* Stated plainly rather than filled with plausible numbers: the backend
          exposes one providers_configured boolean for the whole container, so
          per-service uptime would be invented. */}
      <p className="text-label-sm flex items-start gap-1.5 text-muted-foreground">
        <InfoIcon className="mt-px size-3.5 shrink-0" aria-hidden="true" />
        <span>
          Status reflects the backend&apos;s <code className="font-mono text-[0.95em]">/health</code> response, which
          reports provider wiring for the container as a whole. Latencies shown are medians measured end to end from
          the audit log; per-service uptime is not instrumented.
        </span>
      </p>
    </section>
  );
});
