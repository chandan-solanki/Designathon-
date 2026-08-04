"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { useInvalidateChatSessions } from "@/hooks/use-chat-sessions";
import { streamChat } from "@/services/chat-service";
import type { ChatMessage, Citation, MessageRole } from "@/types/chat";

export type MessagePhase = "waiting" | "revealing" | "resolving" | "done";

export interface DisplayMessage {
  id: string;
  role: MessageRole;
  content: string;
  citations: Citation[];
  citationCount?: number;
  isStreaming?: boolean;
  phase?: MessagePhase;
}

// The backend replays an already-fully-computed answer over SSE with no
// pacing between chunks (see _stream_answer in chat.py) — over localhost the
// whole response can arrive in a single burst, so there's nothing to
// visually "stream" unless the client paces the reveal itself.
const REVEAL_CHUNK_SIZE = 3;
const REVEAL_INTERVAL_MS = 15;
// Deliberate pause after the text finishes revealing, before the sources
// panel appears — citations are already known by this point (they arrive
// with the rest of the SSE payload), this just paces when they're shown.
const RESOLVE_DELAY_MS = 450;

export function useChatStream(initialSessionId?: string) {
  const [sessionId, setSessionId] = useState<string | undefined>(initialSessionId);
  const [messages, setMessages] = useState<DisplayMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const stopRevealRef = useRef<(() => void) | null>(null);
  const invalidateSessions = useInvalidateChatSessions();

  // Cut off mid-reveal (route change, unmount) rather than let a stray
  // setTimeout keep firing setState against a hook instance nobody reads.
  useEffect(() => () => stopRevealRef.current?.(), []);

  const loadHistory = useCallback((history: ChatMessage[]) => {
    setMessages(
      history.map((message) => ({
        id: message.id,
        role: message.role,
        content: message.content,
        citations: message.citations,
        phase: "done",
      }))
    );
  }, []);

  const sendMessage = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || isStreaming) return;

      const wasNewSession = !sessionId;
      const assistantId = `assistant-${Date.now()}`;

      setMessages((prev) => [
        ...prev,
        { id: `user-${Date.now()}`, role: "user", content: trimmed, citations: [] },
        { id: assistantId, role: "assistant", content: "", citations: [], isStreaming: true, phase: "waiting" },
      ]);
      setIsStreaming(true);

      let pendingText = "";
      let pendingCitations: Citation[] = [];
      let mintedSessionId: string | undefined;
      let networkDone = false;
      let networkFailed = false;
      let stopped = false;
      let phase: MessagePhase = "waiting";
      let revealTimer: ReturnType<typeof setTimeout> | undefined;

      function setPhase(next: MessagePhase) {
        phase = next;
        setMessages((prev) => prev.map((m) => (m.id === assistantId ? { ...m, phase: next } : m)));
      }

      function finalize() {
        if (revealTimer) clearTimeout(revealTimer);
        stopRevealRef.current = null;
        abortRef.current = null;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: networkFailed && !m.content ? "Something went wrong generating a response." : m.content,
                  citations: pendingCitations,
                  citationCount: pendingCitations.length,
                  isStreaming: false,
                  phase: "done",
                }
              : m
          )
        );
        if (mintedSessionId) setSessionId(mintedSessionId);
        setIsStreaming(false);
        if (wasNewSession && mintedSessionId) invalidateSessions();
      }

      function tick() {
        if (stopped) {
          if (pendingText) {
            const rest = pendingText;
            pendingText = "";
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + rest } : m))
            );
          }
          finalize();
          return;
        }
        if (pendingText.length > 0) {
          if (phase !== "revealing") setPhase("revealing");
          const chunk = pendingText.slice(0, REVEAL_CHUNK_SIZE);
          pendingText = pendingText.slice(REVEAL_CHUNK_SIZE);
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + chunk } : m))
          );
          revealTimer = setTimeout(tick, REVEAL_INTERVAL_MS);
        } else if (networkDone) {
          if (phase !== "resolving") {
            setPhase("resolving");
            revealTimer = setTimeout(tick, RESOLVE_DELAY_MS);
            return;
          }
          finalize();
        } else {
          revealTimer = setTimeout(tick, REVEAL_INTERVAL_MS);
        }
      }

      stopRevealRef.current = () => {
        stopped = true;
      };
      revealTimer = setTimeout(tick, REVEAL_INTERVAL_MS);

      const controller = new AbortController();
      abortRef.current = controller;

      try {
        await streamChat(
          { message: trimmed, sessionId },
          {
            onToken: (token) => {
              pendingText += token;
            },
            onCitations: (citations, returnedSessionId) => {
              pendingCitations = citations;
              mintedSessionId = returnedSessionId;
              setMessages((prev) =>
                prev.map((m) => (m.id === assistantId ? { ...m, citationCount: citations.length } : m))
              );
            },
          },
          controller.signal
        );
      } catch (error) {
        const aborted = error instanceof DOMException && error.name === "AbortError";
        if (!aborted) networkFailed = true;
      } finally {
        networkDone = true;
      }
    },
    [sessionId, isStreaming, invalidateSessions]
  );

  // "Stop" on an already-computed answer doesn't really mean cancel
  // generation (see module comment) — it aborts the request if it's
  // genuinely still in flight, and otherwise fast-forwards the reveal to
  // whatever's already buffered instead of waiting out the animation.
  const stopGeneration = useCallback(() => {
    abortRef.current?.abort();
    stopRevealRef.current?.();
  }, []);

  return {
    sessionId,
    messages,
    isStreaming,
    sendMessage,
    stopGeneration,
    loadHistory,
    setSessionId,
  };
}
