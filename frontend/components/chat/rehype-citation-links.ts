import type { Element, Root, Text } from "hast";
import { visit } from "unist-util-visit";

import { citationElementId } from "@/components/chat/citation-utils";

const CITATION_RE = /\[(\d+)\]/g;

// Turns bare "[n]" text tokens produced by the model into the same clickable
// citation anchors message-bubble.tsx used to build by hand from plain text
// (see citation-utils.ts) — this is the markdown-rendering equivalent of the
// old renderContentWithCitations() string splitter. Runs as a rehype plugin
// so it sees fully-parsed markdown text nodes, not raw source.
export function rehypeCitationLinks({ citationCount, messageId }: { citationCount: number; messageId: string }) {
  return (tree: Root) => {
    if (citationCount === 0) return;

    visit(tree, "text", (node: Text, index, parent) => {
      if (typeof index !== "number" || !parent) return;
      // Citation markers are prose-only — leave "[1]"-shaped text inside
      // code spans/blocks alone.
      if (parent.type === "element" && (parent as Element).tagName === "code") return;

      CITATION_RE.lastIndex = 0;
      if (!CITATION_RE.test(node.value)) return;
      CITATION_RE.lastIndex = 0;

      const replacement: (Text | Element)[] = [];
      let lastIndex = 0;
      let match: RegExpExecArray | null;
      while ((match = CITATION_RE.exec(node.value))) {
        if (match.index > lastIndex) {
          replacement.push({ type: "text", value: node.value.slice(lastIndex, match.index) });
        }

        const n = Number(match[1]);
        if (n >= 1 && n <= citationCount) {
          replacement.push({
            type: "element",
            tagName: "a",
            properties: { href: `#${citationElementId(messageId, n)}`, dataCitation: "true" },
            children: [{ type: "text", value: match[0] }],
          });
        } else {
          replacement.push({ type: "text", value: match[0] });
        }

        lastIndex = match.index + match[0].length;
      }
      if (lastIndex < node.value.length) {
        replacement.push({ type: "text", value: node.value.slice(lastIndex) });
      }

      parent.children.splice(index, 1, ...replacement);
      return index + replacement.length;
    });
  };
}
