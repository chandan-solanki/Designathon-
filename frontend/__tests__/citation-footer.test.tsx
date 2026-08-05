import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { CitationFooter } from "@/components/chat/citation-footer";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/hooks/use-auth";
import type { Citation } from "@/types/chat";

function renderFooter(citations: Citation[]) {
  return render(
    <AuthProvider>
      <TooltipProvider>
        <CitationFooter citations={citations} messageId="msg-1" />
      </TooltipProvider>
    </AuthProvider>
  );
}

function citation(overrides: Partial<Citation>): Citation {
  return {
    document_id: "doc-1",
    filename: "handbook.pdf",
    page_number: null,
    section_heading: null,
    ...overrides,
  };
}

describe("CitationFooter", () => {
  it("renders nothing when there are no citations", () => {
    const { container } = renderFooter([]);
    expect(container).toBeEmptyDOMElement();
  });

  it("groups multiple citations from the same document into one row", () => {
    renderFooter([
      citation({ document_id: "doc-1", filename: "handbook.pdf", page_number: 2 }),
      citation({ document_id: "doc-1", filename: "handbook.pdf", page_number: 5 }),
      citation({ document_id: "doc-2", filename: "policy.pdf", page_number: 1 }),
    ]);

    // Two document rows, not three individual ones.
    expect(screen.getAllByText("handbook.pdf")).toHaveLength(1);
    expect(screen.getAllByText("policy.pdf")).toHaveLength(1);
    // But every citation number is still present as its own jump target
    // (scoped to the clickable badge — the per-line meta list below also
    // labels each row with its index, as plain non-interactive text).
    expect(screen.getByRole("button", { name: "[1]" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "[2]" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "[3]" })).toBeInTheDocument();
    // Each of handbook.pdf's two citations gets its own labeled meta line.
    expect(screen.getByText("p. 2")).toBeInTheDocument();
    expect(screen.getByText("p. 5")).toBeInTheDocument();
    expect(screen.getByText("3 sources")).toBeInTheDocument();
  });

  it("collapses beyond the threshold behind a 'Show all' toggle", async () => {
    const user = userEvent.setup();
    const citations = Array.from({ length: 6 }, (_, i) =>
      citation({ document_id: `doc-${i}`, filename: `doc-${i}.pdf` })
    );
    renderFooter(citations);

    expect(screen.queryByText("doc-5.pdf")).not.toBeInTheDocument();
    expect(screen.getByText(/Show all 6 sources/)).toBeInTheDocument();

    await user.click(screen.getByText(/Show all 6 sources/));

    expect(screen.getByText("doc-5.pdf")).toBeInTheDocument();
    expect(screen.getByText("Show fewer sources")).toBeInTheDocument();
  });
});
