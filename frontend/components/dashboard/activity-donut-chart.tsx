"use client";

import { useReducedMotion } from "framer-motion";
import { memo, useMemo } from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import type { ActivityBreakdown } from "@/lib/dashboard-metrics";

import { CHART_ANIMATION_MS, TOOLTIP_CONTENT_STYLE, TOOLTIP_LABEL_STYLE } from "./chart-theme";

const SLICE_COLORS = ["var(--chart-1)", "var(--chart-3)", "var(--chart-4)", "var(--chart-2)", "var(--chart-5)"];

const DONUT_HEIGHT = 190;

export const ActivityDonutChart = memo(function ActivityDonutChart({
  breakdown,
}: {
  breakdown: ActivityBreakdown[];
}) {
  const prefersReducedMotion = useReducedMotion();
  const total = useMemo(() => breakdown.reduce((sum, item) => sum + item.count, 0), [breakdown]);

  if (total === 0) {
    return <p className="py-10 text-center text-sm text-muted-foreground">No recorded activity yet.</p>;
  }

  // Stacked, not side-by-side: this panel is four of twelve columns on a large
  // screen, and splitting that width between a fixed 190px donut and the
  // legend left the labels truncated to a single character.
  return (
    <div className="flex flex-col items-center gap-4">
      <div className="relative w-full max-w-47.5 shrink-0">
        <ResponsiveContainer width="100%" height={DONUT_HEIGHT}>
          <PieChart>
            <Pie
              data={breakdown}
              dataKey="count"
              nameKey="label"
              innerRadius="62%"
              outerRadius="92%"
              paddingAngle={2}
              stroke="var(--card)"
              strokeWidth={2}
              isAnimationActive={!prefersReducedMotion}
              animationDuration={CHART_ANIMATION_MS}
            >
              {breakdown.map((item, index) => (
                <Cell key={item.action} fill={SLICE_COLORS[index % SLICE_COLORS.length]} />
              ))}
            </Pie>
            <Tooltip contentStyle={TOOLTIP_CONTENT_STYLE} labelStyle={TOOLTIP_LABEL_STYLE} />
          </PieChart>
        </ResponsiveContainer>
        {/* Centred total — the donut hole is otherwise wasted space, and the
            absolute figure is what anyone reads first. */}
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="font-heading text-xl font-semibold tabular-nums text-foreground">
            {total.toLocaleString()}
          </span>
          <span className="text-label-sm text-muted-foreground">events</span>
        </div>
      </div>

      <ul className="flex w-full min-w-0 flex-col gap-2">
        {breakdown.map((item, index) => (
          <li key={item.action} className="flex items-center gap-2 text-sm">
            <span
              className="size-2.5 shrink-0 rounded-sm"
              style={{ background: SLICE_COLORS[index % SLICE_COLORS.length] }}
              aria-hidden="true"
            />
            <span className="min-w-0 flex-1 truncate text-muted-foreground">{item.label}</span>
            <span className="shrink-0 font-medium tabular-nums text-foreground">
              {item.count.toLocaleString()}
            </span>
            <span className="text-label-sm w-10 shrink-0 text-right tabular-nums text-muted-foreground">
              {((item.count / total) * 100).toFixed(0)}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
});
