import { isValidElement, type ComponentPropsWithoutRef, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";

import { rehypeCitationLinks } from "@/components/chat/rehype-citation-links";
import { scrollToAndFlashCitation } from "@/components/chat/citation-utils";
import { CopyButton } from "@/components/ui/copy-button";

function getTextContent(node: ReactNode): string {
  if (typeof node === "string") return node;
  if (typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(getTextContent).join("");
  if (isValidElement<{ children?: ReactNode }>(node)) return getTextContent(node.props.children);
  return "";
}

function CodeRenderer({ className, children, ...props }: ComponentPropsWithoutRef<"code">) {
  const match = /language-(\w+)/.exec(className ?? "");

  if (!match) {
    return (
      <code
        className="rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-[0.82em] text-foreground"
        {...props}
      >
        {children}
      </code>
    );
  }

  const text = getTextContent(children);
  return (
    <div className="my-2 overflow-hidden rounded-lg border border-border">
      <div className="flex items-center justify-between border-b border-border bg-muted/50 px-3 py-1.5">
        <span className="font-mono text-[11px] text-muted-foreground">{match[1]}</span>
        <CopyButton value={text} label="Copy code" />
      </div>
      <pre className="overflow-x-auto p-3 text-[13px] leading-relaxed">
        <code className={className} {...props}>
          {children}
        </code>
      </pre>
    </div>
  );
}

function LinkRenderer({
  href,
  children,
  ...props
}: ComponentPropsWithoutRef<"a"> & { "data-citation"?: string }) {
  if (props["data-citation"] === "true") {
    return (
      <a
        href={href}
        data-citation="true"
        onClick={(e) => {
          e.preventDefault();
          if (href) scrollToAndFlashCitation(href.slice(1));
        }}
        className="mx-0.5 rounded border border-primary/20 bg-primary/10 px-1 py-px font-mono text-[11px] text-primary no-underline outline-none hover:bg-primary/20 focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        {children}
      </a>
    );
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="rounded text-primary underline underline-offset-2 outline-none hover:text-primary/80 focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      {children}
    </a>
  );
}

const COMPONENTS: Components = {
  a: LinkRenderer,
  code: CodeRenderer,
  // rehype-highlight already wraps block code in <pre><code>; letting `code`
  // own the full block layout (header + <pre>) and neutralizing the default
  // <pre> wrapper here avoids double-nesting <pre><pre>.
  pre: ({ children }) => children,
};

export function MarkdownRenderer({
  content,
  citationCount,
  messageId,
  isStreaming,
}: {
  content: string;
  citationCount: number;
  messageId: string;
  // When true, a blinking block cursor is appended (via CSS, see
  // .markdown-body[data-streaming] in app/globals.css) right after the last
  // rendered block's content — not a sibling DOM node, so it stays visually
  // attached to the last character as the text grows instead of floating on
  // its own line below the markdown output.
  isStreaming?: boolean;
}) {
  return (
    <div
      className="markdown-body font-content max-w-[72ch] text-chat-assistant text-foreground"
      data-streaming={isStreaming ? "true" : undefined}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight, [rehypeCitationLinks, { citationCount, messageId }]]}
        components={COMPONENTS}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
