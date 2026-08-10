"use client";

import { memo, useId } from "react";

import { cn } from "@/lib/utils";

// Hand-rolled SVG rather than a recharts <AreaChart>: a sparkline is one
// polyline and one fill, and there are five of them above the fold. recharts
// would mean five ResponsiveContainers each installing a resize observer and
// measuring on every layout pass, for a graphic with no axes, no tooltip and
// no legend. This renders synchronously with no measurement at all.

const VIEWBOX_WIDTH = 100;
const VIEWBOX_HEIGHT = 32;
const STROKE_INSET = 2;

function buildPoints(values: number[]): { line: string; area: string } | null {
  if (values.length < 2) return null;

  const max = Math.max(...values);
  const min = Math.min(...values);
  // A flat series has no range to normalize against; pin it to the midline
  // rather than dividing by zero.
  const range = max - min || 1;
  const usableHeight = VIEWBOX_HEIGHT - STROKE_INSET * 2;

  const coords = values.map((value, index) => {
    const x = (index / (values.length - 1)) * VIEWBOX_WIDTH;
    const y = max === min ? VIEWBOX_HEIGHT / 2 : STROKE_INSET + (1 - (value - min) / range) * usableHeight;
    return `${x.toFixed(2)},${y.toFixed(2)}`;
  });

  return {
    line: coords.join(" "),
    area: `0,${VIEWBOX_HEIGHT} ${coords.join(" ")} ${VIEWBOX_WIDTH},${VIEWBOX_HEIGHT}`,
  };
}

export const Sparkline = memo(function Sparkline({
  values,
  className,
  label,
}: {
  values: number[];
  className?: string;
  /** Screen-reader description. Omit when an adjacent element already says it. */
  label?: string;
}) {
  const gradientId = useId();
  const points = buildPoints(values);

  if (points === null) {
    return <div className={cn("h-8 w-full", className)} aria-hidden="true" />;
  }

  return (
    <svg
      viewBox={`0 0 ${VIEWBOX_WIDTH} ${VIEWBOX_HEIGHT}`}
      preserveAspectRatio="none"
      className={cn("h-8 w-full overflow-visible", className)}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : "true"}
      focusable="false"
    >
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="currentColor" stopOpacity="0.18" />
          <stop offset="100%" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      <polygon points={points.area} fill={`url(#${gradientId})`} />
      <polyline
        points={points.line}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
});
