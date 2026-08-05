// localStorage-backed recent + saved searches for the Search Explorer
// (app/(app)/search/page.tsx). Scoped per user id, same reasoning as
// conversation-overlay.ts — a shared browser shouldn't mix personas' history.
export interface SearchHistoryEntry {
  query: string;
  topK: number;
  timestamp: number;
}

const RECENT_LIMIT = 15;

function recentKey(userId: string): string {
  return `rag.search_history.recent.${userId}`;
}

function savedKey(userId: string): string {
  return `rag.search_history.saved.${userId}`;
}

function readList(key: string): SearchHistoryEntry[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as SearchHistoryEntry[]) : [];
  } catch {
    return [];
  }
}

function writeList(key: string, entries: SearchHistoryEntry[]): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(key, JSON.stringify(entries));
}

export function getRecentSearches(userId: string): SearchHistoryEntry[] {
  return readList(recentKey(userId));
}

export function pushRecentSearch(userId: string, query: string, topK: number): void {
  const trimmed = query.trim();
  if (!trimmed) return;
  const existing = readList(recentKey(userId)).filter((e) => e.query !== trimmed);
  const next = [{ query: trimmed, topK, timestamp: Date.now() }, ...existing].slice(0, RECENT_LIMIT);
  writeList(recentKey(userId), next);
}

export function clearRecentSearches(userId: string): void {
  writeList(recentKey(userId), []);
}

export function getSavedSearches(userId: string): SearchHistoryEntry[] {
  return readList(savedKey(userId));
}

export function isSearchSaved(userId: string, query: string): boolean {
  return readList(savedKey(userId)).some((e) => e.query === query.trim());
}

export function saveSearch(userId: string, query: string, topK: number): void {
  const trimmed = query.trim();
  if (!trimmed) return;
  const existing = readList(savedKey(userId)).filter((e) => e.query !== trimmed);
  writeList(savedKey(userId), [{ query: trimmed, topK, timestamp: Date.now() }, ...existing]);
}

export function unsaveSearch(userId: string, query: string): void {
  const trimmed = query.trim();
  writeList(
    savedKey(userId),
    readList(savedKey(userId)).filter((e) => e.query !== trimmed)
  );
}
