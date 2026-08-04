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

export function useSessionMessages(sessionId: string | undefined) {
  return useQuery({
    queryKey: ["chat", "sessions", sessionId, "messages"],
    queryFn: () => getSessionMessages(sessionId as string),
    enabled: Boolean(sessionId),
  });
}

export function useInvalidateChatSessions() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: CHAT_SESSIONS_KEY });
}
