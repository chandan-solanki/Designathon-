"use client";

import { AnimatePresence, m } from "framer-motion";
import { Loader2Icon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/hooks/use-auth";
import { CHAT_INPUT_ID, consumeChatInputFocusRequest } from "@/hooks/use-keyboard-shortcuts";
import { DURATION } from "@/lib/motion";

export function ChatInput({
  onSend,
  onStop,
  isStreaming,
}: {
  onSend: (text: string) => void;
  onStop: () => void;
  isStreaming: boolean;
}) {
  const { user } = useAuth();
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Picks up a Ctrl+/ focus request made before this page (or a fresh /chat
  // navigation) existed — see hooks/use-keyboard-shortcuts.ts.
  useEffect(() => {
    if (consumeChatInputFocusRequest()) textareaRef.current?.focus();
  }, []);

  function submit() {
    if (!value.trim() || isStreaming) return;
    onSend(value);
    setValue("");
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-3 rounded-lg border border-input bg-background py-2 pr-2 pl-4 transition-[border-color,box-shadow] duration-150 focus-within:border-primary/50 focus-within:shadow-[0_0_0_3px_color-mix(in_oklch,var(--primary)_12%,transparent)]">
        <Textarea
          id={CHAT_INPUT_ID}
          ref={textareaRef}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          disabled={isStreaming}
          placeholder={isStreaming ? "Waiting for response…" : "Ask about policy, finance or security documentation…"}
          rows={1}
          className="max-h-40 min-h-9 flex-1 resize-none border-none bg-transparent p-0 text-[15px] shadow-none placeholder:transition-opacity placeholder:duration-150 focus:placeholder:opacity-60 focus-visible:ring-0 disabled:bg-transparent dark:bg-transparent dark:disabled:bg-transparent"
        />
        <AnimatePresence mode="wait" initial={false}>
          {isStreaming ? (
            <m.div
              key="stop"
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ duration: DURATION.fast }}
              className="shrink-0"
            >
              <Button type="button" onClick={onStop} title="Fast-forward / stop">
                <Loader2Icon className="size-3.5 animate-spin" />
                Generating…
              </Button>
            </m.div>
          ) : (
            <m.div
              key="send"
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ duration: DURATION.fast }}
              className="shrink-0"
            >
              <Button type="button" onClick={submit} disabled={!value.trim()}>
                Send
              </Button>
            </m.div>
          )}
        </AnimatePresence>
      </div>

      <div className="flex items-center gap-2 px-1 font-mono text-[11px] text-muted-foreground">
        {user && <span>{user.groups.join(" · ")}</span>}
        <span className="text-border">|</span>
        <span>answers cite sources · restricted documents are never surfaced</span>
      </div>
    </div>
  );
}
