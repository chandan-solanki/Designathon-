"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { getSessionMessages, listChatSessions } from "@/services/chat-service";

export const CHAT_SESSIONS_KEY = ["chat", "sessions"] as const;

export function useChatSessions() {
  return useQuery({
    queryKey: CHAT_SESSIONS_KEY,
    queryFn: listChatSessions,
  });
}

// Unlike the sessions list (titles/updated_at change constantly as the user
// chats), a past turn's history is append-only from this query's point of
// view — nothing mutates an already-persisted message — so it's safe to
// treat as fresh far longer than the default 30s (lib/query-client.ts),
// which meant re-opening a conversation you'd viewed a minute ago silently
// refetched it for no reason.
const MESSAGES_STALE_TIME_MS = 5 * 60_000;

export function useSessionMessages(sessionId: string | undefined) {
  return useQuery({
    queryKey: ["chat", "sessions", sessionId, "messages"],
    queryFn: () => getSessionMessages(sessionId as string),
    enabled: Boolean(sessionId),
    staleTime: MESSAGES_STALE_TIME_MS,
  });
}

export function useInvalidateChatSessions() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: CHAT_SESSIONS_KEY });
}
