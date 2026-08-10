"use client";

import { format, subDays } from "date-fns";
import { useReducedMotion } from "framer-motion";
import { memo, useMemo } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { SPARKLINE_DAYS } from "@/lib/dashboard-metrics";

import {
  AXIS_TICK,
  CHART_ANIMATION_MS,
  TOOLTIP_CONTENT_STYLE,
  TOOLTIP_LABEL_STYLE,
} from "./chart-theme";

/** Share of questions per day that retrieved at least one chunk. A dip is not
 *  necessarily a fault — it is also what a run of genuinely out-of-corpus
 *  questions looks like, which is the system declining to answer correctly. */
export const RetrievalSuccessChart = memo(function RetrievalSuccessChart({
  series,
  average,
}: {
  series: number[];
  average: number | null;
}) {
  const prefersReducedMotion = useReducedMotion();

  const data = useMemo(() => {
    const today = new Date();
    return series.map((value, index) => ({
      date: format(subDays(today, SPARKLINE_DAYS - 1 - index), "MMM d"),
      rate: value,
    }));
  }, [series]);

  return (
    <ResponsiveContainer width="100%" height={200}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 3" />
        <XAxis
          dataKey="date"
          tickLine={false}
          axisLine={{ stroke: "var(--border)" }}
          tick={AXIS_TICK}
          interval={3}
          minTickGap={8}
        />
        <YAxis
          domain={[0, 100]}
          tickLine={false}
          axisLine={false}
          tick={AXIS_TICK}
          width={38}
          tickFormatter={(value: number) => `${value}%`}
        />
        <Tooltip
          cursor={{ stroke: "var(--border)", strokeWidth: 1 }}
          contentStyle={TOOLTIP_CONTENT_STYLE}
          labelStyle={TOOLTIP_LABEL_STYLE}
          formatter={(value) => [typeof value === "number" ? `${value.toFixed(0)}%` : "—", "Retrieved a chunk"]}
        />
        {average !== null && (
          <ReferenceLine
            y={average * 100}
            stroke="var(--muted-foreground)"
            strokeDasharray="4 4"
            strokeOpacity={0.6}
          />
        )}
        <Line
          type="monotone"
          dataKey="rate"
          name="Retrieved a chunk"
          stroke="var(--chart-3)"
          strokeWidth={2}
          dot={false}
          activeDot={{ r: 4 }}
          isAnimationActive={!prefersReducedMotion}
          animationDuration={CHART_ANIMATION_MS}
        />
      </LineChart>
    </ResponsiveContainer>
  );
});
