import { useSyncExternalStore } from "react";

import type { ChatMessage, ChatSession } from "@/types/chat";

// The backend has no rename/pin/delete/duplicate endpoints (frozen this
// sprint — see docs/IMPLEMENTATION_ROADMAP.md Sprint 13 constraints), so this
// is a client-only overlay on top of GET /chat/sessions: per-conversation
// metadata (custom title, pinned, hidden) plus fully local "fork" sessions
// created by Duplicate. Everything here is pure and localStorage-backed, and
// scoped per user id so signing in as a different demo persona on the same
// browser doesn't leak one user's renames/pins onto another's session list.
const LOCAL_SESSION_PREFIX = "local-";

export interface OverlayEntry {
  customTitle?: string;
  pinned?: boolean;
  pinnedAt?: number;
  hidden?: boolean;
}

type Overlay = Record<string, OverlayEntry>;

export interface LocalSession {
  id: string;
  title: string;
  sourceSessionId: string;
  createdAt: string;
  messages: ChatMessage[];
}

type LocalSessionStore = Record<string, LocalSession>;

export interface ConversationListItem {
  id: string;
  title: string | null;
  createdAt: string;
  updatedAt: string;
  pinned: boolean;
  pinnedAt?: number;
  isLocal: boolean;
}

function overlayKey(userId: string): string {
  return `rag.conversation_overlay.${userId}`;
}

function localSessionsKey(userId: string): string {
  return `rag.local_sessions.${userId}`;
}

function readJson<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

const CHANGE_EVENT = "rag.conversation_overlay.change";

function writeJson(key: string, value: unknown): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(key, JSON.stringify(value));
  // Rename/pin/delete/duplicate can be triggered from several independent
  // components at once (sidebar row menu, chat header menu, command
  // palette) — broadcasting a change event is what lets all of them stay in
  // sync without prop-drilling a shared store, mirroring the pattern
  // lib/user-settings.ts already uses for the same reason.
  window.dispatchEvent(new CustomEvent(CHANGE_EVENT));
}

// A plain incrementing counter, bumped only from inside the event listener
// itself (not on every read) — useSyncExternalStore requires getSnapshot to
// return the *same* value across calls until something really changes, so
// this can't be `Date.now()` or any other value recomputed per-call.
let overlayVersion = 0;

function subscribeToConversationChanges(callback: () => void): () => void {
  function handleChange() {
    overlayVersion++;
    callback();
  }
  window.addEventListener(CHANGE_EVENT, handleChange);
  window.addEventListener("storage", handleChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, handleChange);
    window.removeEventListener("storage", handleChange);
  };
}

// Returns a number that changes every time any conversation-overlay write
// happens (this tab or another) — components that read
// mergeConversationList()/getOverlay() include this in a useMemo dependency
// array to recompute reactively despite localStorage itself not being
// observable.
export function useConversationOverlayVersion(): number {
  return useSyncExternalStore(
    subscribeToConversationChanges,
    () => overlayVersion,
    () => 0
  );
}

export function isLocalSessionId(sessionId: string | undefined | null): boolean {
  return Boolean(sessionId?.startsWith(LOCAL_SESSION_PREFIX));
}

export function getOverlay(userId: string): Overlay {
  return readJson(overlayKey(userId), {} as Overlay);
}

function updateOverlayEntry(userId: string, sessionId: string, patch: Partial<OverlayEntry>): void {
  const overlay = getOverlay(userId);
  overlay[sessionId] = { ...overlay[sessionId], ...patch };
  writeJson(overlayKey(userId), overlay);
}

export function renameSession(userId: string, sessionId: string, title: string): void {
  const trimmed = title.trim();
  updateOverlayEntry(userId, sessionId, { customTitle: trimmed || undefined });
}

export function togglePin(userId: string, sessionId: string, pinned: boolean): void {
  updateOverlayEntry(userId, sessionId, { pinned, pinnedAt: pinned ? Date.now() : undefined });
}

// "Delete" removes the conversation from this browser's list only — there is
// no DELETE /chat/sessions endpoint, and the session (plus its audit-log
// trail) remains on the server. Callers must disclose this in the
// confirmation dialog rather than implying real deletion.
export function hideSession(userId: string, sessionId: string): void {
  if (isLocalSessionId(sessionId)) {
    removeLocalSession(userId, sessionId);
    return;
  }
  updateOverlayEntry(userId, sessionId, { hidden: true });
}

export function getLocalSessions(userId: string): LocalSessionStore {
  return readJson(localSessionsKey(userId), {} as LocalSessionStore);
}

export function getLocalSession(userId: string, id: string): LocalSession | undefined {
  return getLocalSessions(userId)[id];
}

export function createLocalFork(
  userId: string,
  sourceSessionId: string,
  title: string,
  messages: ChatMessage[]
): LocalSession {
  const store = getLocalSessions(userId);
  const id = `${LOCAL_SESSION_PREFIX}${crypto.randomUUID()}`;
  const fork: LocalSession = {
    id,
    title: `Copy of ${title}`,
    sourceSessionId,
    createdAt: new Date().toISOString(),
    messages,
  };
  store[id] = fork;
  writeJson(localSessionsKey(userId), store);
  return fork;
}

export function removeLocalSession(userId: string, id: string): void {
  const store = getLocalSessions(userId);
  if (!(id in store)) return;
  delete store[id];
  writeJson(localSessionsKey(userId), store);
}

export type ConversationSortKey = "recent" | "name";

// Builds the sidebar/command-palette view-model: real sessions (minus hidden
// ones) + local forks, titles/pin state from the overlay applied on top,
// pinned conversations always first (most-recently-pinned first within that
// group), then sorted by the requested key.
export function mergeConversationList(
  sessions: ChatSession[],
  userId: string,
  sortKey: ConversationSortKey = "recent"
): ConversationListItem[] {
  const overlay = getOverlay(userId);
  const localSessions = Object.values(getLocalSessions(userId));

  const items: ConversationListItem[] = [
    ...sessions
      .filter((s) => !overlay[s.id]?.hidden)
      .map((s) => ({
        id: s.id,
        title: overlay[s.id]?.customTitle ?? s.title,
        createdAt: s.created_at,
        updatedAt: s.updated_at,
        pinned: overlay[s.id]?.pinned ?? false,
        pinnedAt: overlay[s.id]?.pinnedAt,
        isLocal: false,
      })),
    ...localSessions.map((ls) => ({
      id: ls.id,
      title: overlay[ls.id]?.customTitle ?? ls.title,
      createdAt: ls.createdAt,
      updatedAt: ls.createdAt,
      pinned: overlay[ls.id]?.pinned ?? false,
      pinnedAt: overlay[ls.id]?.pinnedAt,
      isLocal: true,
    })),
  ];

  items.sort((a, b) => {
    if (a.pinned !== b.pinned) return a.pinned ? -1 : 1;
    if (a.pinned && b.pinned) return (b.pinnedAt ?? 0) - (a.pinnedAt ?? 0);
    if (sortKey === "name") {
      return (a.title || "Untitled conversation").localeCompare(b.title || "Untitled conversation");
    }
    return new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime();
  });

  return items;
}
