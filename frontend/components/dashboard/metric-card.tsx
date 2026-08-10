"use client";

import { animate, m, useMotionValue, useReducedMotion, useTransform } from "framer-motion";
import { ArrowDownRightIcon, ArrowRightIcon, ArrowUpRightIcon, type LucideIcon } from "lucide-react";
import { memo, useEffect, useState } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { DURATION } from "@/lib/motion";
import { formatTrend, type Trend } from "@/lib/dashboard-metrics";
import { cn } from "@/lib/utils";

import { Sparkline } from "./sparkline";

export type MetricTone = "neutral" | "positive" | "warning" | "critical";

const TONE_STYLES: Record<MetricTone, { badge: string; accent: string }> = {
  neutral: { badge: "bg-muted text-muted-foreground", accent: "text-muted-foreground" },
  positive: { badge: "bg-success/12 text-success", accent: "text-success" },
  warning: { badge: "bg-warning/15 text-warning", accent: "text-warning" },
  critical: { badge: "bg-destructive/12 text-destructive", accent: "text-destructive" },
};

function CountUp({ value, format }: { value: number; format: (n: number) => string }) {
  const prefersReducedMotion = useReducedMotion();
  const motionValue = useMotionValue(prefersReducedMotion ? value : 0);
  const display = useTransform(motionValue, format);

  useEffect(() => {
    if (prefersReducedMotion) {
      motionValue.set(value);
      return;
    }
    const controls = animate(motionValue, value, { duration: 0.7, ease: [0.16, 1, 0.3, 1] });
    return controls.stop;
  }, [value, motionValue, prefersReducedMotion]);

  return <m.span>{display}</m.span>;
}

/** Trend chip. `lowerIsBetter` flips only the colour, never the arrow — the
 *  arrow reports which way the number moved, the colour reports whether that
 *  was good, and conflating them makes a latency drop read as a regression. */
function TrendChip({ trend, lowerIsBetter = false }: { trend: Trend; lowerIsBetter?: boolean }) {
  const label = formatTrend(trend);

  if (trend.percent === null) {
    return (
      <span className="text-label-sm rounded-md bg-muted px-1.5 py-0.5 text-muted-foreground">{label}</span>
    );
  }

  const improved = lowerIsBetter ? trend.direction === "down" : trend.direction === "up";
  const worsened = lowerIsBetter ? trend.direction === "up" : trend.direction === "down";
  const Icon =
    trend.direction === "up" ? ArrowUpRightIcon : trend.direction === "down" ? ArrowDownRightIcon : ArrowRightIcon;

  return (
    <span
      className={cn(
        "text-label-sm inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 font-medium tabular-nums",
        improved && "bg-success/12 text-success",
        worsened && "bg-destructive/10 text-destructive",
        !improved && !worsened && "bg-muted text-muted-foreground"
      )}
    >
      <Icon className="size-3" aria-hidden="true" />
      {label}
    </span>
  );
}

export interface MetricCardProps {
  label: string;
  /** Raw value, animated. Pass `null` when there is nothing to show yet. */
  value: number | null;
  format: (value: number) => string;
  icon: LucideIcon;
  trend?: Trend;
  /** Set for metrics where a falling number is an improvement (latency). */
  lowerIsBetter?: boolean;
  status?: { label: string; tone: MetricTone };
  series?: number[];
  /** Extra context under the value — kept short, one line. */
  caption?: string;
  isLoading?: boolean;
}

export const MetricCard = memo(function MetricCard({
  label,
  value,
  format,
  icon: Icon,
  trend,
  lowerIsBetter,
  status,
  series,
  caption,
  isLoading,
}: MetricCardProps) {
  // The sparkline sits behind the trend row and is decorative, so the whole
  // card is a single group for hover rather than each part reacting.
  const [hovered, setHovered] = useState(false);

  return (
    <m.div
      onHoverStart={() => setHovered(true)}
      onHoverEnd={() => setHovered(false)}
      whileHover={{ y: -2 }}
      transition={{ duration: DURATION.fast, ease: [0.4, 0, 0.2, 1] }}
      className={cn(
        "group relative flex h-full flex-col justify-between gap-4 overflow-hidden rounded-2xl bg-card p-5",
        "ring-1 ring-foreground/8 transition-shadow duration-200",
        "hover:shadow-[0_1px_2px_rgba(0,0,0,0.04),0_8px_24px_-8px_rgba(0,0,0,0.12)]",
        "dark:ring-foreground/12 dark:hover:shadow-[0_1px_2px_rgba(0,0,0,0.3),0_8px_24px_-8px_rgba(0,0,0,0.5)]"
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary/8 text-primary">
            <Icon className="size-4" aria-hidden="true" />
          </span>
          <span className="text-label-sm text-muted-foreground">{label}</span>
        </div>
        {status && (
          <span
            className={cn(
              "text-label-sm shrink-0 rounded-full px-2 py-0.5 font-medium",
              TONE_STYLES[status.tone].badge
            )}
          >
            {status.label}
          </span>
        )}
      </div>

      <div className="flex flex-col gap-1">
        {isLoading ? (
          <Skeleton className="h-9 w-24" />
        ) : (
          <span className="font-heading text-[1.75rem] leading-none font-semibold tracking-tight text-foreground tabular-nums">
            {value === null ? "—" : <CountUp value={value} format={format} />}
          </span>
        )}
        {caption && <span className="text-label-sm text-muted-foreground">{caption}</span>}
      </div>

      <div className="flex items-end justify-between gap-4">
        {trend ? <TrendChip trend={trend} lowerIsBetter={lowerIsBetter} /> : <span />}
        {series && series.length > 1 && (
          <div
            className={cn(
              "w-24 shrink-0 transition-colors duration-200",
              hovered ? "text-primary" : "text-primary/50"
            )}
          >
            <Sparkline values={series} />
          </div>
        )}
      </div>
    </m.div>
  );
});
