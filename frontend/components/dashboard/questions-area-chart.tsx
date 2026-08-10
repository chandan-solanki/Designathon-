"use client";

import { format, subDays } from "date-fns";
import { useReducedMotion } from "framer-motion";
import { memo, useMemo } from "react";
import { Area, AreaChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { SPARKLINE_DAYS } from "@/lib/dashboard-metrics";

import {
  AXIS_TICK,
  CHART_ANIMATION_MS,
  CHART_HEIGHT,
  TOOLTIP_CONTENT_STYLE,
  TOOLTIP_LABEL_STYLE,
} from "./chart-theme";

export const QuestionsAreaChart = memo(function QuestionsAreaChart({
  chat,
  search,
}: {
  chat: number[];
  search: number[];
}) {
  const prefersReducedMotion = useReducedMotion();

  const data = useMemo(() => {
    const today = new Date();
    return chat.map((chatCount, index) => ({
      date: format(subDays(today, SPARKLINE_DAYS - 1 - index), "MMM d"),
      chat: chatCount,
      search: search[index] ?? 0,
    }));
  }, [chat, search]);

  return (
    <ResponsiveContainer width="100%" height={CHART_HEIGHT}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="questions-chat-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.35} />
            <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0.02} />
          </linearGradient>
          <linearGradient id="questions-search-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--chart-3)" stopOpacity={0.3} />
            <stop offset="100%" stopColor="var(--chart-3)" stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 3" />
        <XAxis
          dataKey="date"
          tickLine={false}
          axisLine={{ stroke: "var(--border)" }}
          tick={AXIS_TICK}
          interval={2}
          minTickGap={8}
        />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={AXIS_TICK} width={32} />
        <Tooltip
          cursor={{ stroke: "var(--border)", strokeWidth: 1 }}
          contentStyle={TOOLTIP_CONTENT_STYLE}
          labelStyle={TOOLTIP_LABEL_STYLE}
        />
        <Legend wrapperStyle={{ fontSize: 12, color: "var(--muted-foreground)" }} iconType="circle" iconSize={8} />
        <Area
          type="monotone"
          dataKey="chat"
          name="Chat answers"
          stackId="questions"
          stroke="var(--chart-1)"
          strokeWidth={2}
          fill="url(#questions-chat-fill)"
          isAnimationActive={!prefersReducedMotion}
          animationDuration={CHART_ANIMATION_MS}
        />
        <Area
          type="monotone"
          dataKey="search"
          name="Searches"
          stackId="questions"
          stroke="var(--chart-3)"
          strokeWidth={2}
          fill="url(#questions-search-fill)"
          isAnimationActive={!prefersReducedMotion}
          animationDuration={CHART_ANIMATION_MS}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
});
