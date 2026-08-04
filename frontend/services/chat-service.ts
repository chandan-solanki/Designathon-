import { apiClient } from "@/lib/api-client";
import { clearStoredSession, getStoredToken } from "@/lib/auth-storage";
import type { ChatMessage, ChatSession, Citation } from "@/types/chat";

export async function listChatSessions(): Promise<ChatSession[]> {
  const { data } = await apiClient.get<ChatSession[]>("/chat/sessions");
  return data;
}

export async function getSessionMessages(sessionId: string, limit?: number): Promise<ChatMessage[]> {
  const { data } = await apiClient.get<ChatMessage[]>(`/chat/sessions/${sessionId}/messages`, {
    params: { limit },
  });
  return data;
}

interface StreamChatHandlers {
  onToken: (token: string) => void;
  onCitations: (citations: Citation[], sessionId: string) => void;
}

// EventSource can't send a POST body or an Authorization header, and the
// backend's /chat contract requires both (see chat.py) — so the SSE stream
// is parsed by hand off a raw fetch() ReadableStream instead.
export async function streamChat(
  params: { message: string; sessionId?: string },
  handlers: StreamChatHandlers,
  signal?: AbortSignal
): Promise<void> {
  const token = getStoredToken();
  const response = await fetch("/api/v1/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message: params.message, session_id: params.sessionId }),
    signal,
  });

  if (response.status === 401) {
    clearStoredSession();
    if (typeof window !== "undefined") window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  if (!response.ok || !response.body) {
    throw new Error(`Chat request failed with status ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const rawEvents = buffer.split("\n\n");
    buffer = rawEvents.pop() ?? "";

    for (const rawEvent of rawEvents) {
      if (!rawEvent.trim()) continue;

      let eventName = "message";
      let dataLine = "";
      for (const line of rawEvent.split("\n")) {
        if (line.startsWith("event:")) eventName = line.slice("event:".length).trim();
        else if (line.startsWith("data:")) dataLine += line.slice("data:".length).trim();
      }
      if (!dataLine) continue;

      const payload = JSON.parse(dataLine);
      if (eventName === "token") {
        handlers.onToken(payload.token as string);
      } else if (eventName === "citations") {
        handlers.onCitations(payload.citations as Citation[], payload.session_id as string);
      }
    }
  }
}
