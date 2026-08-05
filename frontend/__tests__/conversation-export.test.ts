import { describe, expect, it } from "vitest";

import { toJson, toMarkdown } from "@/lib/conversation-export";
import type { ChatMessage } from "@/types/chat";

const SESSION = { id: "s1", title: "Remote work policy" };

const MESSAGES: ChatMessage[] = [
  { id: "m1", role: "user", content: "What is the remote work policy?", citations: [], created_at: "2024-01-01T10:00:00Z" },
  {
    id: "m2",
    role: "assistant",
    content: "Employees may work remotely up to 3 days a week [1].",
    citations: [
      { document_id: "d1", filename: "handbook.pdf", page_number: 4, section_heading: "Remote Work" },
    ],
    created_at: "2024-01-01T10:00:05Z",
  },
];

describe("conversation-export", () => {
  it("toMarkdown includes the title, every turn, and a sources list for cited turns", () => {
    const md = toMarkdown(SESSION, MESSAGES);
    expect(md).toContain("# Remote work policy");
    expect(md).toContain("What is the remote work policy?");
    expect(md).toContain("Employees may work remotely up to 3 days a week [1].");
    expect(md).toContain("handbook.pdf");
    expect(md).toContain("Remote Work");
    expect(md).toContain("p. 4");
  });

  it("toMarkdown falls back to a placeholder title for an untitled session", () => {
    const md = toMarkdown({ id: "s2", title: null }, MESSAGES);
    expect(md).toContain("# Untitled conversation");
  });

  it("toJson round-trips role/content/citations/timestamp for every message", () => {
    const json = JSON.parse(toJson(SESSION, MESSAGES));
    expect(json.id).toBe("s1");
    expect(json.title).toBe("Remote work policy");
    expect(json.messages).toHaveLength(2);
    expect(json.messages[1]).toMatchObject({
      role: "assistant",
      content: MESSAGES[1].content,
      citations: MESSAGES[1].citations,
      created_at: "2024-01-01T10:00:05Z",
    });
    expect(typeof json.exported_at).toBe("string");
  });
});
