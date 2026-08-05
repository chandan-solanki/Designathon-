import { beforeEach, describe, expect, it } from "vitest";

import {
  createLocalFork,
  getLocalSession,
  getOverlay,
  hideSession,
  isLocalSessionId,
  mergeConversationList,
  removeLocalSession,
  renameSession,
  togglePin,
} from "@/lib/conversation-overlay";
import type { ChatMessage, ChatSession } from "@/types/chat";

const USER = "user-1";

const SESSIONS: ChatSession[] = [
  { id: "s1", title: "First conversation", created_at: "2024-01-01T00:00:00Z", updated_at: "2024-01-03T00:00:00Z" },
  { id: "s2", title: "Second conversation", created_at: "2024-01-02T00:00:00Z", updated_at: "2024-01-02T00:00:00Z" },
  { id: "s3", title: "Zebra conversation", created_at: "2024-01-01T00:00:00Z", updated_at: "2024-01-01T00:00:00Z" },
];

const MESSAGES: ChatMessage[] = [
  { id: "m1", role: "user", content: "Hello", citations: [], created_at: "2024-01-01T00:00:00Z" },
];

beforeEach(() => {
  window.localStorage.clear();
});

describe("conversation-overlay", () => {
  it("renameSession overrides the displayed title without touching the server session", () => {
    renameSession(USER, "s1", "My renamed chat");
    const list = mergeConversationList(SESSIONS, USER);
    expect(list.find((i) => i.id === "s1")?.title).toBe("My renamed chat");
  });

  it("renameSession with an empty string clears the override back to the server title", () => {
    renameSession(USER, "s1", "Temp title");
    renameSession(USER, "s1", "   ");
    const list = mergeConversationList(SESSIONS, USER);
    expect(list.find((i) => i.id === "s1")?.title).toBe("First conversation");
  });

  it("togglePin sorts pinned conversations first, most-recently-pinned first", () => {
    togglePin(USER, "s3", true);
    togglePin(USER, "s2", true);
    const list = mergeConversationList(SESSIONS, USER);
    expect(list.map((i) => i.id)).toEqual(["s2", "s3", "s1"]);
    expect(list[0].pinned).toBe(true);
  });

  it("hideSession removes a conversation from the merged list without deleting it from `sessions`", () => {
    hideSession(USER, "s2");
    const list = mergeConversationList(SESSIONS, USER);
    expect(list.map((i) => i.id)).not.toContain("s2");
    expect(SESSIONS.some((s) => s.id === "s2")).toBe(true);
  });

  it("sorts by name when requested, pinned items still always first", () => {
    togglePin(USER, "s1", true);
    const list = mergeConversationList(SESSIONS, USER, "name");
    expect(list.map((i) => i.id)).toEqual(["s1", "s2", "s3"]);
  });

  it("createLocalFork produces a local-prefixed id carrying the full transcript", () => {
    const fork = createLocalFork(USER, "s1", "First conversation", MESSAGES);
    expect(isLocalSessionId(fork.id)).toBe(true);
    expect(fork.title).toBe("Copy of First conversation");
    expect(getLocalSession(USER, fork.id)?.messages).toEqual(MESSAGES);

    const list = mergeConversationList(SESSIONS, USER);
    expect(list.some((i) => i.id === fork.id && i.isLocal)).toBe(true);
  });

  it("removeLocalSession drops the fork from the merged list", () => {
    const fork = createLocalFork(USER, "s1", "First conversation", MESSAGES);
    removeLocalSession(USER, fork.id);
    expect(getLocalSession(USER, fork.id)).toBeUndefined();
    const list = mergeConversationList(SESSIONS, USER);
    expect(list.some((i) => i.id === fork.id)).toBe(false);
  });

  it("hideSession on a local fork id removes the fork instead of writing a hidden overlay entry", () => {
    const fork = createLocalFork(USER, "s1", "First conversation", MESSAGES);
    hideSession(USER, fork.id);
    expect(getLocalSession(USER, fork.id)).toBeUndefined();
    expect(getOverlay(USER)[fork.id]).toBeUndefined();
  });

  it("scopes overlay data per user", () => {
    renameSession("user-a", "s1", "A's title");
    renameSession("user-b", "s1", "B's title");
    expect(mergeConversationList(SESSIONS, "user-a").find((i) => i.id === "s1")?.title).toBe("A's title");
    expect(mergeConversationList(SESSIONS, "user-b").find((i) => i.id === "s1")?.title).toBe("B's title");
  });
});
