"use client";

import { ArrowDownIcon, ShieldCheckIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { ChatHeader } from "@/components/chat/chat-header";
import { ChatInput } from "@/components/chat/chat-input";
import { MessageBubble } from "@/components/chat/message-bubble";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/hooks/use-auth";
import { useSessionMessages } from "@/hooks/use-chat-sessions";
import { useChatStream, type DisplayMessage, type MessagePhase } from "@/hooks/use-chat-stream";
import { getLocalSession, isLocalSessionId, removeLocalSession } from "@/lib/conversation-overlay";
import { DEMO_PERSONAS } from "@/types/auth";
import type { ChatMessage } from "@/types/chat";

function toChatMessages(messages: DisplayMessage[]): ChatMessage[] {
  return messages.map((m) => ({
    id: m.id,
    role: m.role,
    content: m.content,
    citations: m.citations,
    created_at: new Date(m.createdAt).toISOString(),
  }));
}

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
  // Duplicate() (sidebar/chat-header) creates a local-only "fork" session
  // with no backend session_id — it's read from localStorage, and the
  // first message sent while viewing one mints a genuine new backend
  // session exactly like starting a brand-new chat (see the mint effect
  // below), rather than trying to replay history through the LLM again.
  const isLocal = isLocalSessionId(sessionId);
  const {
    messages,
    isStreaming,
    sendMessage,
    stopGeneration,
    loadHistory,
    regenerate,
    sessionId: mintedSessionId,
  } = useChatStream(isLocal ? undefined : sessionId);
  const historyQuery = useSessionMessages(isLocal ? undefined : sessionId);
  const scrollRef = useRef<HTMLDivElement>(null);
  const turnsRef = useRef<HTMLDivElement>(null);
  const loadedHistoryFor = useRef<string | undefined>(undefined);
  const isNearBottomRef = useRef(true);
  const [showJumpToLatest, setShowJumpToLatest] = useState(false);

  useEffect(() => {
    if (!sessionId || loadedHistoryFor.current === sessionId) return;
    if (isLocal) {
      const local = user && getLocalSession(user.id, sessionId);
      if (local) {
        loadHistory(local.messages);
        loadedHistoryFor.current = sessionId;
      }
    } else if (historyQuery.data) {
      loadHistory(historyQuery.data);
      loadedHistoryFor.current = sessionId;
    }
  }, [sessionId, isLocal, user, historyQuery.data, loadHistory]);

  useEffect(() => {
    // Only auto-follow the stream if the user was already near the bottom —
    // if they've scrolled up to reread earlier messages, don't yank them
    // back down on every token.
    //
    // `behavior: "instant"` is deliberate, not an oversight — this effect
    // re-fires on every reveal tick while streaming (every ~15ms, see
    // REVEAL_INTERVAL_MS in use-chat-stream.ts). The container also has
    // `scroll-smooth` (CSS scroll-behavior) for the deliberate "Jump to
    // latest" button below, but "smooth" here would retarget a still-
    // in-flight browser scroll animation on every single tick — for the
    // whole duration of a response, that animation never actually finishes,
    // so it keeps re-asserting "we're at the bottom" and steamrolls any
    // attempt to grab the scrollbar and scroll up mid-stream. "instant"
    // bypasses the CSS scroll-behavior for just this call, snapping in one
    // frame instead of animating, so it can't fight a manual scroll that
    // happens between ticks.
    if (isNearBottomRef.current) {
      scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "instant" });
    }
  }, [messages]);


  useEffect(() => {
    // A brand-new conversation (or a local fork's first real message) only
    // gets its session_id from the terminal SSE "citations" event (see
    // chat-service.ts) — once it arrives, move the URL to /chat/[id] so a
    // refresh or back-navigation doesn't lose it, and retire the now-
    // superseded local fork in favor of the real session.
    if ((!sessionId || isLocal) && mintedSessionId) {
      if (isLocal && user && sessionId) removeLocalSession(user.id, sessionId);
      router.replace(`/chat/${mintedSessionId}`);
    }
  }, [sessionId, isLocal, mintedSessionId, router, user]);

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

  const isLoadingHistory = Boolean(sessionId) && !isLocal && historyQuery.isLoading && messages.length === 0;
  const showEmptyState = !isLoadingHistory && messages.length === 0;

  useEffect(() => {
    // The [messages] effect above is not enough on its own: it runs the moment
    // `messages` changes, but the turns container keeps *growing* afterwards —
    // MarkdownRenderer is a dynamic import, so the answer first paints as a
    // one-line "…" placeholder, and the content serif and any code blocks lay
    // out later still. Scrolling to a scrollHeight that isn't final yet left an
    // opened conversation parked at scrollTop 0 with the Sources footer
    // permanently below the fold (measured: 267px short, and it never
    // recovered, because nothing scrolls afterwards to re-trigger it).
    //
    // Watching the container's own box re-pins on every growth instead, and
    // only while the reader hasn't deliberately scrolled away.
    const scroller = scrollRef.current;
    const turns = turnsRef.current;
    if (!scroller || !turns) return;

    const observer = new ResizeObserver(() => {
      if (!isNearBottomRef.current) return;
      scroller.scrollTo({ top: scroller.scrollHeight, behavior: "instant" });
    });
    observer.observe(turns);
    // The scroller too, not just its content: resizing the window (or opening
    // devtools, or the sidebar collapsing) changes clientHeight without
    // changing the content, which otherwise leaves the view stranded
    // mid-conversation with no event to correct it.
    observer.observe(scroller);
    return () => observer.disconnect();
    // Re-attaches when the turns container itself mounts or unmounts.
  }, [isLoadingHistory, showEmptyState]);
  const persona = DEMO_PERSONAS.find((p) => p.email === user?.email);
  const firstName = (persona?.displayName ?? user?.email ?? "").split(" ")[0];
  const title = showEmptyState ? "New chat" : messages[0]?.content?.slice(0, 60) || "New chat";
  const getMessages = useMemo(() => () => toChatMessages(messages), [messages]);

  const lastMessage = messages[messages.length - 1];
  const liveStatus =
    lastMessage?.role === "assistant" && lastMessage.phase ? PHASE_STATUS[lastMessage.phase] : "";

  return (
    <div className="flex h-full min-w-0 flex-col">
      <ChatHeader title={title} sessionId={sessionId} getMessages={getMessages} />

      <div className="relative min-h-0 flex-1 overflow-hidden">
        <div ref={scrollRef} onScroll={handleScroll} className="h-full overflow-y-auto overscroll-contain scroll-smooth">
          <div aria-live="polite" className="sr-only">
            {liveStatus}
          </div>

          {isLoadingHistory && (
            <div className="mx-auto flex max-w-3xl flex-col gap-8 p-4 py-8 sm:p-6">
              {Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="flex gap-3.5">
                  <Skeleton className="size-6.5 shrink-0 rounded-full" />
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
                      className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-border p-3 text-left text-sm text-foreground transition-colors hover:border-primary/40 hover:bg-primary/5"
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
              <div
                ref={turnsRef}
                data-chat-turns
                className="mx-auto flex w-full max-w-(--chat-max-width) flex-col gap-8 p-4 py-8 sm:p-6"
              >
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

        {/* Deliberately no bottom fade gradient here. One was tried, to soften
            the mid-glyph clip where content meets the container edge, but a
            fade over a *scrollable* region dims text the reader is still
            trying to read — scrolled up, the last visible line washed out to
            near-invisible and looked like the answer was being truncated. A
            hard clip is the honest edge: it reads as "more below", which is
            what the scrollbar and Jump-to-latest already say. */}
        {showJumpToLatest && (
          <button
            type="button"
            onClick={jumpToLatest}
            className="absolute bottom-4 left-1/2 z-10 flex -translate-x-1/2 cursor-pointer items-center gap-1.5 rounded-full border border-border bg-background px-3 py-1.5 text-xs font-medium text-foreground shadow-md transition-colors hover:bg-muted"
          >
            <ArrowDownIcon className="size-3.5" />
            Jump to latest
          </button>
        )}
      </div>

      <div className="mx-auto w-full max-w-(--chat-max-width) p-4 sm:p-6">
        <ChatInput onSend={handleSend} onStop={stopGeneration} isStreaming={isStreaming} />
      </div>
    </div>
  );
}
