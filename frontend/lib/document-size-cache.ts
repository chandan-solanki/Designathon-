// The backend never returns a file size for a document (see DocumentSummary /
// Document in types/document.ts) and the API contract is frozen for this
// sprint, so sizes are only knowable for documents uploaded from this browser
// — captured client-side at upload time and cached here. Documents uploaded
// elsewhere, or before this cache existed, simply have no entry.
const STORAGE_KEY = "rag.document_sizes";

function readCache(): Record<string, number> {
  if (typeof window === "undefined") return {};
  try {
    return JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? "{}") as Record<string, number>;
  } catch {
    return {};
  }
}

export function recordDocumentSize(documentId: string, bytes: number): void {
  if (typeof window === "undefined") return;
  const cache = readCache();
  cache[documentId] = bytes;
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(cache));
}

export function getDocumentSize(documentId: string): number | undefined {
  return readCache()[documentId];
}
