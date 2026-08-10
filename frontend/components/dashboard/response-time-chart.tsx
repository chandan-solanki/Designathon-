"use client";

import { format, subDays } from "date-fns";
import { useReducedMotion } from "framer-motion";
import { memo, useMemo } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { SPARKLINE_DAYS } from "@/lib/dashboard-metrics";

import {
  AXIS_TICK,
  CHART_ANIMATION_MS,
  CHART_HEIGHT,
  TOOLTIP_CONTENT_STYLE,
  TOOLTIP_LABEL_STYLE,
} from "./chart-theme";

/** Mean end-to-end latency per day, from audit `latency_ms`. Days with no
 *  traffic are rendered as an empty slot rather than a zero bar, so an idle
 *  day doesn't read as an instantaneous response. */
export const ResponseTimeChart = memo(function ResponseTimeChart({ series }: { series: number[] }) {
  const prefersReducedMotion = useReducedMotion();

  const data = useMemo(() => {
    const today = new Date();
    return series.map((value, index) => ({
      date: format(subDays(today, SPARKLINE_DAYS - 1 - index), "MMM d"),
      seconds: value === 0 ? null : value / 1000,
    }));
  }, [series]);

  const values = data.map((d) => d.seconds).filter((v): v is number => v !== null);
  const mean = values.length === 0 ? 0 : values.reduce((sum, v) => sum + v, 0) / values.length;

  return (
    <ResponsiveContainer width="100%" height={CHART_HEIGHT}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 3" />
        <XAxis
          dataKey="date"
          tickLine={false}
          axisLine={{ stroke: "var(--border)" }}
          tick={AXIS_TICK}
          interval={2}
          minTickGap={8}
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          tick={AXIS_TICK}
          width={40}
          tickFormatter={(value: number) => `${value.toFixed(1)}s`}
        />
        <Tooltip
          cursor={{ fill: "var(--muted)", opacity: 0.5 }}
          contentStyle={TOOLTIP_CONTENT_STYLE}
          labelStyle={TOOLTIP_LABEL_STYLE}
          formatter={(value) => [typeof value === "number" ? `${value.toFixed(2)} s` : "—", "Mean response"]}
        />
        <Bar
          dataKey="seconds"
          name="Mean response"
          radius={[4, 4, 0, 0]}
          maxBarSize={22}
          isAnimationActive={!prefersReducedMotion}
          animationDuration={CHART_ANIMATION_MS}
        >
          {data.map((entry, index) => (
            // Days slower than the period mean are tinted warm — the outlier
            // is the only thing worth looking at on a latency chart.
            <Cell
              key={index}
              fill={entry.seconds !== null && entry.seconds > mean ? "var(--chart-4)" : "var(--chart-1)"}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
});
