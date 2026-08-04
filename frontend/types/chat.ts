export type MessageRole = "system" | "user" | "assistant";

export interface Citation {
  document_id: string;
  filename: string;
  page_number: number | null;
  section_heading: string | null;
}

export interface ChatSession {
  id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  role: MessageRole;
  content: string;
  citations: Citation[];
  created_at: string;
}

export interface ChatRequest {
  message: string;
  session_id?: string;
}

// Client-side view model for a message still being streamed in, before the
// terminal `citations` SSE event has arrived.
export interface StreamingMessage {
  id: string;
  role: "assistant";
  content: string;
  citations: Citation[];
  isStreaming: boolean;
}
