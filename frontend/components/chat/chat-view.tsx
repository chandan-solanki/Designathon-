"use client";

import { ArrowDownIcon, ShieldCheckIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ChatHeader } from "@/components/chat/chat-header";
import { ChatInput } from "@/components/chat/chat-input";
import { MessageBubble } from "@/components/chat/message-bubble";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/hooks/use-auth";
import { useSessionMessages } from "@/hooks/use-chat-sessions";
import { useChatStream, type MessagePhase } from "@/hooks/use-chat-stream";
import { DEMO_PERSONAS } from "@/types/auth";

const SUGGESTED_QUESTIONS = [
  "What is the remote work policy?",
  "How many days of paid time off do I get?",
  "What can I claim for a home office setup?",
  "How long do we retain audit log records?",
];

const NEAR_BOTTOM_THRESHOLD_PX = 120;

const PHASE_STATUS: Record<MessagePhase, string> = {
  waiting: "Searching knowledge base",
  revealing: "Generating response",
  resolving: "Resolving citations",
  done: "Response ready",
};

export function ChatView({ sessionId }: { sessionId?: string }) {
  const router = useRouter();
  const { user } = useAuth();
  const {
    messages,
    isStreaming,
    sendMessage,
    stopGeneration,
    loadHistory,
    regenerate,
    sessionId: mintedSessionId,
  } = useChatStream(sessionId);
  const historyQuery = useSessionMessages(sessionId);
  const scrollRef = useRef<HTMLDivElement>(null);
  const loadedHistoryFor = useRef<string | undefined>(undefined);
  const isNearBottomRef = useRef(true);
  const [showJumpToLatest, setShowJumpToLatest] = useState(false);

  useEffect(() => {
    if (sessionId && historyQuery.data && loadedHistoryFor.current !== sessionId) {
      loadHistory(historyQuery.data);
      loadedHistoryFor.current = sessionId;
    }
  }, [sessionId, historyQuery.data, loadHistory]);

  useEffect(() => {
    // Only auto-follow the stream if the user was already near the bottom —
    // if they've scrolled up to reread earlier messages, don't yank them
    // back down on every token.
    if (isNearBottomRef.current) {
      scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
    }
  }, [messages]);

  useEffect(() => {
    // A brand-new conversation only gets its session_id from the terminal
    // SSE "citations" event (see chat-service.ts) — once it arrives, move
    // the URL to /chat/[id] so a refresh or back-navigation doesn't lose it.
    if (!sessionId && mintedSessionId) {
      router.replace(`/chat/${mintedSessionId}`);
    }
  }, [sessionId, mintedSessionId, router]);

  function handleScroll() {
    const el = scrollRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    const near = distanceFromBottom < NEAR_BOTTOM_THRESHOLD_PX;
    isNearBottomRef.current = near;
    setShowJumpToLatest(!near && messages.length > 0);
  }

  function jumpToLatest() {
    isNearBottomRef.current = true;
    setShowJumpToLatest(false);
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }

  function handleSend(text: string) {
    isNearBottomRef.current = true;
    setShowJumpToLatest(false);
    sendMessage(text);
  }

  const isLoadingHistory = Boolean(sessionId) && historyQuery.isLoading && messages.length === 0;
  const showEmptyState = !isLoadingHistory && messages.length === 0;
  const persona = DEMO_PERSONAS.find((p) => p.email === user?.email);
  const firstName = (persona?.displayName ?? user?.email ?? "").split(" ")[0];
  const title = showEmptyState ? "New chat" : messages[0]?.content?.slice(0, 60) || "New chat";

  const lastMessage = messages[messages.length - 1];
  const liveStatus =
    lastMessage?.role === "assistant" && lastMessage.phase ? PHASE_STATUS[lastMessage.phase] : "";

  return (
    <div className="flex h-full min-w-0 flex-col">
      <ChatHeader title={title} sessionId={sessionId} />

      <div className="relative min-h-0 flex-1">
        <div ref={scrollRef} onScroll={handleScroll} className="h-full overflow-y-auto scroll-smooth">
          <div aria-live="polite" className="sr-only">
            {liveStatus}
          </div>

          {isLoadingHistory && (
            <div className="mx-auto flex max-w-3xl flex-col gap-8 p-4 py-8 sm:p-6">
              {Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="flex gap-3.5">
                  <Skeleton className="size-[26px] shrink-0 rounded-full" />
                  <div className="flex-1">
                    <Skeleton className="h-4 w-3/4" />
                    <Skeleton className="mt-2 h-4 w-1/2" />
                  </div>
                </div>
              ))}
            </div>
          )}

          {showEmptyState && (
            <div className="mx-auto flex h-full max-w-2xl flex-col items-center justify-center gap-6 px-4 text-center">
              <div className="flex size-11 items-center justify-center rounded-full bg-primary">
                <ShieldCheckIcon className="size-5 text-primary-foreground" />
              </div>
              <div>
                <h2 className="font-heading text-section text-foreground">
                  What do you need to know{firstName ? `, ${firstName}` : ""}?
                </h2>
                <p className="mt-2 max-w-md text-sm text-muted-foreground">
                  Ask anything about company policy, finance or security documentation. Answers are assembled
                  only from documents your groups can access, and every claim is cited.
                </p>
              </div>

              <div className="w-full">
                <div className="mb-2.5 text-left font-mono text-[10px] tracking-[1.2px] text-muted-foreground uppercase">
                  Suggested{firstName ? ` for ${firstName}` : ""}
                </div>
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {SUGGESTED_QUESTIONS.map((q, i) => (
                    <button
                      key={q}
                      onClick={() => handleSend(q)}
                      className="flex items-start gap-2.5 rounded-lg border border-border p-3 text-left text-sm text-foreground transition-colors hover:border-primary/40 hover:bg-primary/5"
                    >
                      <span className="mt-0.5 shrink-0 font-mono text-xs text-muted-foreground">
                        {String(i + 1).padStart(2, "0")}
                      </span>
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {!isLoadingHistory && !showEmptyState && (
            // Anchor short conversations to the bottom (near the input)
            // instead of leaving them stranded at the top of the scroll
            // area with a large empty gap below — min-h-full + justify-end
            // still scrolls normally once content overflows the container.
            <div className="flex min-h-full flex-col justify-end">
              <div className="mx-auto flex w-full max-w-3xl flex-col gap-8 p-4 py-8 sm:p-6">
                {messages.map((message, i) => (
                  <MessageBubble
                    key={message.id}
                    message={message}
                    isLast={i === messages.length - 1}
                    onRegenerate={() => regenerate(message.id)}
                  />
                ))}
              </div>
            </div>
          )}
        </div>

        {showJumpToLatest && (
          <button
            type="button"
            onClick={jumpToLatest}
            className="absolute bottom-4 left-1/2 flex -translate-x-1/2 items-center gap-1.5 rounded-full border border-border bg-background px-3 py-1.5 text-xs font-medium text-foreground shadow-md transition-colors hover:bg-muted"
          >
            <ArrowDownIcon className="size-3.5" />
            Jump to latest
          </button>
        )}
      </div>

      <div className="mx-auto w-full max-w-3xl p-4 sm:p-6">
        <ChatInput onSend={handleSend} onStop={stopGeneration} isStreaming={isStreaming} />
      </div>
    </div>
  );
}
