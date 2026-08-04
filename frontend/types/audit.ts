export interface AuditEntry {
  id: string;
  user_id: string;
  action: string;
  timestamp: string;
  resource_id: string | null;
  detail: string | null;
  query: string | null;
  rewritten_query: string | null;
  retrieved_chunk_ids: string[];
  answer_snippet: string | null;
  latency_ms: number | null;
}
