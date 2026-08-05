import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MarkdownRenderer } from "@/components/chat/markdown-renderer";

describe("MarkdownRenderer", () => {
  it("renders GFM markdown (bold, lists)", () => {
    render(<MarkdownRenderer content={"- **Term**: definition"} citationCount={0} messageId="m1" />);
    expect(screen.getByRole("listitem")).toHaveTextContent("Term: definition");
    expect(screen.getByText("Term").tagName).toBe("STRONG");
  });

  it("turns in-range [n] markers into clickable citation anchors", () => {
    render(<MarkdownRenderer content={"See the policy [1] for details."} citationCount={1} messageId="m1" />);
    const link = screen.getByRole("link", { name: "[1]" });
    expect(link).toHaveAttribute("href", "#citation-m1-1");
    expect(link).toHaveAttribute("data-citation", "true");
  });

  it("leaves out-of-range [n] markers as plain text", () => {
    render(<MarkdownRenderer content={"No sources here [9]."} citationCount={0} messageId="m1" />);
    expect(screen.queryByRole("link", { name: "[9]" })).not.toBeInTheDocument();
    expect(screen.getByText(/\[9\]/)).toBeInTheDocument();
  });

  it("does not linkify [n]-shaped text inside code spans", () => {
    render(<MarkdownRenderer content={"Use `array[1]` to index."} citationCount={5} messageId="m1" />);
    expect(screen.queryByRole("link", { name: "[1]" })).not.toBeInTheDocument();
    expect(screen.getByText("array[1]")).toBeInTheDocument();
  });

  it("renders a fenced code block with a copy button", () => {
    render(<MarkdownRenderer content={"```js\nconsole.log('hi')\n```"} citationCount={0} messageId="m1" />);
    expect(screen.getByText("js")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy code" })).toBeInTheDocument();
  });

  it("marks the wrapper data-streaming when isStreaming is true, so the CSS typing cursor (app/globals.css) attaches to the last block", () => {
    const { container, rerender } = render(
      <MarkdownRenderer content={"Generating…"} citationCount={0} messageId="m1" isStreaming />
    );
    expect(container.querySelector(".markdown-body")).toHaveAttribute("data-streaming", "true");

    rerender(<MarkdownRenderer content={"Done."} citationCount={0} messageId="m1" isStreaming={false} />);
    expect(container.querySelector(".markdown-body")).not.toHaveAttribute("data-streaming");
  });
});
