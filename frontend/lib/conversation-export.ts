import { format } from "date-fns";

import type { ChatMessage } from "@/types/chat";

export type ExportFormat = "markdown" | "pdf" | "json";

interface ExportableSession {
  id: string;
  title: string | null;
}

function conversationTitle(session: ExportableSession): string {
  return session.title || "Untitled conversation";
}

function safeFilename(title: string): string {
  return title.replace(/[^a-z0-9]+/gi, "-").replace(/^-+|-+$/g, "").slice(0, 60) || "conversation";
}

function citationList(message: ChatMessage): string {
  if (message.citations.length === 0) return "";
  return message.citations
    .map((c, i) => {
      const meta = [c.section_heading, c.page_number != null ? `p. ${c.page_number}` : null]
        .filter(Boolean)
        .join(" · ");
      return `  [${i + 1}] ${c.filename}${meta ? ` — ${meta}` : ""}`;
    })
    .join("\n");
}

export function toMarkdown(session: ExportableSession, messages: ChatMessage[]): string {
  const title = conversationTitle(session);
  const lines: string[] = [`# ${title}`, "", `Exported ${format(new Date(), "PPpp")}`, ""];

  for (const message of messages) {
    const who = message.role === "user" ? "You" : message.role === "assistant" ? "Assistant" : "System";
    lines.push(`## ${who} — ${format(new Date(message.created_at), "PPpp")}`, "", message.content, "");
    const citations = citationList(message);
    if (citations) lines.push("**Sources:**", citations, "");
  }

  return lines.join("\n");
}

export function toJson(session: ExportableSession, messages: ChatMessage[]): string {
  return JSON.stringify(
    {
      id: session.id,
      title: conversationTitle(session),
      exported_at: new Date().toISOString(),
      messages: messages.map((m) => ({
        role: m.role,
        content: m.content,
        citations: m.citations,
        created_at: m.created_at,
      })),
    },
    null,
    2
  );
}

export function downloadFile(filename: string, mimeType: string, content: string): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function buildPrintHtml(session: ExportableSession, messages: ChatMessage[]): string {
  const title = conversationTitle(session);
  const body = messages
    .map((message) => {
      const who = message.role === "user" ? "You" : message.role === "assistant" ? "Assistant" : "System";
      const citationsHtml =
        message.citations.length > 0
          ? `<div class="sources"><strong>Sources</strong><ol>${message.citations
              .map((c) => {
                const meta = [c.section_heading, c.page_number != null ? `p. ${c.page_number}` : null]
                  .filter(Boolean)
                  .join(" · ");
                return `<li>${escapeHtml(c.filename)}${meta ? ` — ${escapeHtml(meta)}` : ""}</li>`;
              })
              .join("")}</ol></div>`
          : "";
      return `<section class="turn turn-${message.role}">
        <div class="turn-header">${who} <span class="timestamp">${format(new Date(message.created_at), "PPpp")}</span></div>
        <div class="turn-content">${escapeHtml(message.content).replace(/\n/g, "<br>")}</div>
        ${citationsHtml}
      </section>`;
    })
    .join("\n");

  return `<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>${escapeHtml(title)}</title>
<style>
  body { font-family: -apple-system, Segoe UI, sans-serif; color: #111; max-width: 720px; margin: 2rem auto; padding: 0 1rem; }
  h1 { font-size: 1.5rem; margin-bottom: 0.25rem; }
  .meta { color: #666; font-size: 0.85rem; margin-bottom: 2rem; }
  .turn { margin-bottom: 1.5rem; padding-bottom: 1rem; border-bottom: 1px solid #e5e5e5; }
  .turn-header { font-weight: 600; margin-bottom: 0.4rem; }
  .timestamp { font-weight: 400; color: #888; font-size: 0.8rem; }
  .turn-content { line-height: 1.6; white-space: pre-wrap; }
  .sources { margin-top: 0.6rem; font-size: 0.85rem; color: #444; }
  .sources ol { margin: 0.3rem 0 0 1.2rem; padding: 0; }
  @media print { body { margin: 0; } }
</style>
</head>
<body>
  <h1>${escapeHtml(title)}</h1>
  <div class="meta">Exported ${format(new Date(), "PPpp")}</div>
  ${body}
</body>
</html>`;
}

// Prints via a hidden iframe rather than window.open() — avoids popup
// blockers entirely, and the iframe's own document gives us a clean,
// app-chrome-free print target instead of trying to print the live app UI.
export function printConversation(session: ExportableSession, messages: ChatMessage[]): void {
  const html = buildPrintHtml(session, messages);
  const iframe = document.createElement("iframe");
  iframe.style.position = "fixed";
  iframe.style.right = "0";
  iframe.style.bottom = "0";
  iframe.style.width = "0";
  iframe.style.height = "0";
  iframe.style.border = "0";
  document.body.appendChild(iframe);

  const doc = iframe.contentDocument;
  if (!doc) {
    iframe.remove();
    return;
  }
  doc.open();
  doc.write(html);
  doc.close();

  const cleanup = () => iframe.remove();
  iframe.contentWindow?.addEventListener("afterprint", cleanup);
  // Fallback in case afterprint never fires (e.g. print dialog cancelled in
  // a way the browser doesn't report) — the iframe is invisible either way.
  setTimeout(cleanup, 60_000);

  iframe.contentWindow?.focus();
  iframe.contentWindow?.print();
}

export function exportConversation(
  formatType: ExportFormat,
  session: ExportableSession,
  messages: ChatMessage[]
): string {
  const title = conversationTitle(session);
  const base = safeFilename(title);

  if (formatType === "markdown") {
    const filename = `${base}.md`;
    downloadFile(filename, "text/markdown", toMarkdown(session, messages));
    return filename;
  }
  if (formatType === "json") {
    const filename = `${base}.json`;
    downloadFile(filename, "application/json", toJson(session, messages));
    return filename;
  }
  printConversation(session, messages);
  return `${base}.pdf`;
}
