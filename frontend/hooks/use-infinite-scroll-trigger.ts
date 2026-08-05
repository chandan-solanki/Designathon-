"use client";

import { useEffect, useRef } from "react";

// Fires onLoadMore when a sentinel element scrolls into view — attach the
// returned ref to an element placed just after the last row. Used to make an
// existing "Load more" button (e.g. audit-log/page.tsx's limit-bump pattern)
// also trigger on scroll, without removing the button itself: it stays as a
// fallback for keyboard users and anyone whose browser doesn't support
// IntersectionObserver.
export function useInfiniteScrollTrigger(onLoadMore: () => void, enabled: boolean) {
  const sentinelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!enabled) return;
    const el = sentinelRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) onLoadMore();
      },
      { rootMargin: "200px" }
    );
    observer.observe(el);
    return () => observer.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled]);

  return sentinelRef;
}
