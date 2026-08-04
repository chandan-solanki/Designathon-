"use client";

import { eachDayOfInterval, format, isSameDay, subDays } from "date-fns";
import { useMemo } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { ChatSession } from "@/types/chat";
import type { DocumentSummary } from "@/types/document";

const WINDOW_DAYS = 14;

export function ActivityChart({ sessions, documents }: { sessions: ChatSession[]; documents: DocumentSummary[] }) {
  const data = useMemo(() => {
    const days = eachDayOfInterval({ start: subDays(new Date(), WINDOW_DAYS - 1), end: new Date() });
    return days.map((day) => ({
      date: format(day, "MMM d"),
      sessions: sessions.filter((s) => isSameDay(new Date(s.created_at), day)).length,
      documents: documents.filter((d) => isSameDay(new Date(d.uploaded_at), day)).length,
    }));
  }, [sessions, documents]);

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--border)" />
        <XAxis
          dataKey="date"
          tickLine={false}
          axisLine={{ stroke: "var(--border)" }}
          tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
          interval={1}
        />
        <YAxis
          allowDecimals={false}
          tickLine={false}
          axisLine={false}
          tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
          width={32}
        />
        <Tooltip
          cursor={{ fill: "var(--muted)" }}
          contentStyle={{
            background: "var(--popover)",
            border: "1px solid var(--border)",
            borderRadius: 8,
            fontSize: 12,
            color: "var(--popover-foreground)",
          }}
          labelStyle={{ color: "var(--foreground)", fontWeight: 600 }}
        />
        <Legend wrapperStyle={{ fontSize: 12, color: "var(--muted-foreground)" }} iconType="circle" iconSize={8} />
        <Bar dataKey="sessions" name="Chat sessions" fill="var(--chart-1)" radius={[4, 4, 0, 0]} maxBarSize={18} />
        <Bar
          dataKey="documents"
          name="Documents uploaded"
          fill="var(--chart-2)"
          radius={[4, 4, 0, 0]}
          maxBarSize={18}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}
