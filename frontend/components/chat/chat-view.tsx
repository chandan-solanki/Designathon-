"use client";

import { ShieldCheckIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";

import { ChatHeader } from "@/components/chat/chat-header";
import { ChatInput } from "@/components/chat/chat-input";
import { MessageBubble } from "@/components/chat/message-bubble";
import { useAuth } from "@/hooks/use-auth";
import { useSessionMessages } from "@/hooks/use-chat-sessions";
import { useChatStream } from "@/hooks/use-chat-stream";
import { DEMO_PERSONAS } from "@/types/auth";

const SUGGESTED_QUESTIONS = [
  "What is the remote work policy?",
  "How many days of paid time off do I get?",
  "What can I claim for a home office setup?",
  "How long do we retain audit log records?",
];

export function ChatView({ sessionId }: { sessionId?: string }) {
  const router = useRouter();
  const { user } = useAuth();
  const {
    messages,
    isStreaming,
    sendMessage,
    stopGeneration,
    loadHistory,
    sessionId: mintedSessionId,
  } = useChatStream(sessionId);
  const historyQuery = useSessionMessages(sessionId);
  const scrollRef = useRef<HTMLDivElement>(null);
  const loadedHistoryFor = useRef<string | undefined>(undefined);

  useEffect(() => {
    if (sessionId && historyQuery.data && loadedHistoryFor.current !== sessionId) {
      loadHistory(historyQuery.data);
      loadedHistoryFor.current = sessionId;
    }
  }, [sessionId, historyQuery.data, loadHistory]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    // A brand-new conversation only gets its session_id from the terminal
    // SSE "citations" event (see chat-service.ts) — once it arrives, move
    // the URL to /chat/[id] so a refresh or back-navigation doesn't lose it.
    if (!sessionId && mintedSessionId) {
      router.replace(`/chat/${mintedSessionId}`);
    }
  }, [sessionId, mintedSessionId, router]);

  const showEmptyState = messages.length === 0;
  const persona = DEMO_PERSONAS.find((p) => p.email === user?.email);
  const firstName = (persona?.displayName ?? user?.email ?? "").split(" ")[0];
  const title = showEmptyState ? "New chat" : messages[0]?.content?.slice(0, 60) || "New chat";

  return (
    <div className="flex h-full min-w-0 flex-col">
      <ChatHeader title={title} sessionId={sessionId} />

      <div ref={scrollRef} className="flex-1 overflow-y-auto">
        {showEmptyState ? (
            <div className="mx-auto flex h-full max-w-2xl flex-col items-center justify-center gap-6 px-4 text-center">
              <div className="flex size-11 items-center justify-center rounded-full bg-primary">
                <ShieldCheckIcon className="size-5 text-primary-foreground" />
              </div>
              <div>
                <h2 className="font-heading text-2xl font-bold text-foreground">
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
                      onClick={() => sendMessage(q)}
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
          ) : (
            <div className="mx-auto flex max-w-3xl flex-col gap-8 p-4 py-8 sm:p-6">
              {messages.map((message) => (
                <MessageBubble key={message.id} message={message} />
              ))}
            </div>
          )}
        </div>

      <div className="mx-auto w-full max-w-3xl p-4 sm:p-6">
        <ChatInput onSend={sendMessage} onStop={stopGeneration} isStreaming={isStreaming} />
      </div>
    </div>
  );
}
