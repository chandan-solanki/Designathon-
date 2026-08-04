export interface SearchRequest {
  query: string;
  top_k?: number;
}

export interface SearchResult {
  chunk_id: string;
  document_id: string;
  score: number;
  text: string;
  page_number: number | null;
  section_heading: string | null;
}

export interface SearchResponse {
  query: string;
  results: SearchResult[];
}
