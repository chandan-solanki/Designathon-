// Shared motion language for the app-wide micro-interaction pass — every
// file below reuses these instead of re-picking its own duration/easing, so
// the whole app reads as one consistent motion system (Linear/Notion-style:
// fast, subtle, no bounce) rather than a dozen independently-tuned values.
export const EASE_OUT = [0.4, 0, 0.2, 1] as const;

export const DURATION = {
  tap: 0.12,
  fast: 0.15,
  base: 0.2,
  slow: 0.3,
} as const;

// Fade + translateY(8px) stagger, for list/grid entrances (dashboard cards,
// document rows, search results, audit rows). Only fires on the container's
// initial mount — a re-render with new data does not replay it, since
// framer-motion only runs the enter transition once per mount.
export const staggerContainer = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.04 } },
};

export const staggerItem = {
  hidden: { opacity: 0, y: 8 },
  visible: { opacity: 1, y: 0, transition: { duration: DURATION.base, ease: EASE_OUT } },
};
