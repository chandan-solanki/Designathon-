// Shared recharts styling so the four dashboard charts read as one family
// rather than four independently-tuned graphics. Every colour is a theme
// token, so light/dark switching needs no JS.

export const AXIS_TICK = { fill: "var(--muted-foreground)", fontSize: 11 } as const;

export const TOOLTIP_CONTENT_STYLE = {
  background: "var(--popover)",
  border: "1px solid var(--border)",
  borderRadius: 12,
  fontSize: 12,
  color: "var(--popover-foreground)",
  boxShadow: "0 8px 24px -8px rgba(0,0,0,0.18)",
  padding: "8px 10px",
} as const;

export const TOOLTIP_LABEL_STYLE = { color: "var(--foreground)", fontWeight: 600 } as const;

export const CHART_HEIGHT = 240;

/** recharts animates on mount by default; this is the duration used when the
 *  viewer has not asked for reduced motion. */
export const CHART_ANIMATION_MS = 500;
