"use client";

import { useEffect } from "react";

// The authenticated app shell (this component's only mount point, via
// app/(app)/layout.tsx) is a fixed h-dvh region with its own internal
// scroll containers — the sidebar list, the chat message pane, and <main>
// itself. There's never a legitimate reason for the *document* to scroll
// here, unlike /login, which intentionally uses min-h-dvh so the page can
// grow past the viewport and scroll on short screens with many persona
// cards. Locking body scroll for exactly this route tree removes the
// window-edge scrollbar some browsers still render for a few pixels of
// overflow (e.g. from fixed-position popover/toast content) that doesn't
// belong to any single component to fix, without touching /login's
// intentionally-scrollable page.
export function LockBodyScroll() {
  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, []);

  return null;
}
