"use client";

import { AnimatePresence, motion } from "framer-motion";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

export function PageTransition({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  // Key by top-level section only ("/chat/abc123" -> "chat"), not the full
  // path — chat mints a new /chat/[id] URL mid-stream (see chat-view.tsx's
  // router.replace) and switches between sessions via the sidebar; keying by
  // full pathname would remount the whole tree on every session change and
  // drop in-flight streaming state.
  const section = pathname.split("/")[1] || "root";

  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={section}
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0 }}
        transition={{ duration: 0.15, ease: "easeOut" }}
        className="h-full"
      >
        {children}
      </motion.div>
    </AnimatePresence>
  );
}
