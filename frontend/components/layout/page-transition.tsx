"use client";

import { AnimatePresence, m } from "framer-motion";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { DURATION, EASE_OUT } from "@/lib/motion";
import { useIsChatStreaming } from "@/lib/streaming-status";

export function PageTransition({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  // Key by top-level section only ("/chat/abc123" -> "chat"), not the full
  // path — chat mints a new /chat/[id] URL mid-stream (see chat-view.tsx's
  // router.replace) and switches between sessions via the sidebar; keying by
  // full pathname would remount the whole tree on every session change and
  // drop in-flight streaming state.
  const section = pathname.split("/")[1] || "root";
  // A chat answer actively revealing shouldn't have its section compete for
  // visual attention with a fade/slide transition — see
  // lib/streaming-status.ts (set from hooks/use-chat-stream.ts). Skipping the
  // animation, not the AnimatePresence/key structure, keeps in-flight
  // streaming state intact exactly as before.
  const isStreaming = useIsChatStreaming();

  return (
    <AnimatePresence mode="wait" initial={false}>
      <m.div
        key={section}
        initial={isStreaming ? false : { opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        exit={isStreaming ? undefined : { opacity: 0 }}
        transition={{ duration: DURATION.base, ease: EASE_OUT }}
        className="h-full"
      >
        {children}
      </m.div>
    </AnimatePresence>
  );
}
