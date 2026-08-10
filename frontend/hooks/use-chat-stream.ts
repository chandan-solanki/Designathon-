"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { useInvalidateChatSessions } from "@/hooks/use-chat-sessions";
import { setChatStreaming } from "@/lib/streaming-status";
import { getStreamingSpeedMultiplier } from "@/lib/user-settings";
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
  createdAt: number;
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
  // Also clears the cross-component streaming flag (lib/streaming-status.ts)
  // so PageTransition doesn't get stuck skipping its animation forever if
  // the user navigates away mid-stream.
  useEffect(() => () => {
    stopRevealRef.current?.();
    setChatStreaming(false);
  }, []);

  const loadHistory = useCallback((history: ChatMessage[]) => {
    setMessages(
      history.map((message) => ({
        id: message.id,
        role: message.role,
        content: message.content,
        citations: message.citations,
        phase: "done",
        createdAt: new Date(message.created_at).getTime(),
      }))
    );
  }, []);

  const sendMessage = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || isStreaming) return;

      const wasNewSession = !sessionId;
      const now = Date.now();
      const assistantId = `assistant-${now}`;

      // Read once per send (not reactively mid-stream) — matches the
      // Settings page's "Streaming speed" control (lib/user-settings.ts).
      // "instant" (multiplier 0) reveals the whole answer in a single tick
      // instead of looping at a 0ms interval, which would still be N
      // separate renders for a long answer.
      const speedMultiplier = getStreamingSpeedMultiplier();
      const isInstant = speedMultiplier === 0;
      const revealChunkSize = isInstant ? Number.MAX_SAFE_INTEGER : REVEAL_CHUNK_SIZE;
      const revealIntervalMs = isInstant ? 0 : Math.round(REVEAL_INTERVAL_MS * speedMultiplier);
      const resolveDelayMs = Math.round(RESOLVE_DELAY_MS * speedMultiplier);

      setMessages((prev) => [
        ...prev,
        { id: `user-${now}`, role: "user", content: trimmed, citations: [], createdAt: now },
        {
          id: assistantId,
          role: "assistant",
          content: "",
          citations: [],
          isStreaming: true,
          phase: "waiting",
          createdAt: now,
        },
      ]);
      setIsStreaming(true);
      setChatStreaming(true);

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
        setChatStreaming(false);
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
          const chunk = pendingText.slice(0, revealChunkSize);
          pendingText = pendingText.slice(revealChunkSize);
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + chunk } : m))
          );
          revealTimer = setTimeout(tick, revealIntervalMs);
        } else if (networkDone) {
          if (phase !== "resolving") {
            setPhase("resolving");
            revealTimer = setTimeout(tick, resolveDelayMs);
            return;
          }
          finalize();
        } else {
          revealTimer = setTimeout(tick, revealIntervalMs);
        }
      }

      stopRevealRef.current = () => {
        stopped = true;
      };
      revealTimer = setTimeout(tick, revealIntervalMs);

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

  // The backend has no dedicated "regenerate" endpoint — the only way to get
  // a fresh generation is to resubmit the question as a normal new turn, so
  // this re-sends the prior user message rather than replacing anything in
  // place. Restricted by the caller to the most recent assistant message.
  const regenerate = useCallback(
    (assistantId: string) => {
      const index = messages.findIndex((m) => m.id === assistantId);
      if (index === -1) return;
      const priorUser = [...messages.slice(0, index)].reverse().find((m) => m.role === "user");
      if (priorUser) sendMessage(priorUser.content);
    },
    [messages, sendMessage]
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
    regenerate,
  };
}
