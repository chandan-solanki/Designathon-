import { describe, expect, it } from "vitest";

import {
  activityBreakdown,
  computeTrend,
  dailyAverages,
  dailyCounts,
  documentMetrics,
  formatDuration,
  formatTrend,
  knowledgeBaseMetrics,
  latencyMetrics,
  median,
  questionMetrics,
  retrievalMetrics,
  windowTrend,
} from "@/lib/dashboard-metrics";
import type { AuditEntry } from "@/types/audit";
import type { DocumentSummary } from "@/types/document";

// Fixed "now" so every windowed assertion is deterministic.
const NOW = new Date("2026-08-07T12:00:00.000Z");

function daysAgo(days: number, hour = 10): string {
  const date = new Date(NOW);
  date.setDate(date.getDate() - days);
  date.setHours(hour, 0, 0, 0);
  return date.toISOString();
}

function auditEntry(overrides: Partial<AuditEntry> = {}): AuditEntry {
  return {
    id: Math.random().toString(36).slice(2),
    user_id: "admin@example.com",
    action: "chat.query",
    timestamp: daysAgo(0),
    resource_id: null,
    detail: null,
    query: "what is the password policy",
    rewritten_query: null,
    retrieved_chunk_ids: ["chunk-a"],
    answer_snippet: null,
    latency_ms: 1000,
    ...overrides,
  };
}

function doc(overrides: Partial<DocumentSummary> = {}): DocumentSummary {
  return {
    id: Math.random().toString(36).slice(2),
    filename: "policy.pdf",
    status: "indexed",
    uploaded_at: daysAgo(0),
    ...overrides,
  };
}

describe("computeTrend", () => {
  it("reports a percentage change against the previous window", () => {
    expect(computeTrend(120, 100)).toMatchObject({ percent: 20, direction: "up", isNew: false });
    expect(computeTrend(80, 100)).toMatchObject({ percent: -20, direction: "down" });
  });

  it("returns null rather than inventing a percentage when the previous window was empty", () => {
    const trend = computeTrend(5, 0);
    expect(trend.percent).toBeNull();
    expect(trend.isNew).toBe(true);
    expect(formatTrend(trend)).toBe("New");
  });

  it("treats zero-to-zero as flat, not new", () => {
    const trend = computeTrend(0, 0);
    expect(trend.isNew).toBe(false);
    expect(trend.direction).toBe("flat");
    expect(formatTrend(trend)).toBe("No change");
  });

  it("does not call sub-half-percent noise a movement", () => {
    expect(computeTrend(1000, 1002).direction).toBe("flat");
  });
});

describe("dailyCounts", () => {
  it("buckets timestamps by calendar day, oldest first", () => {
    // Oldest first: the 2-days-ago entry lands at index 0, today's two at the end.
    const series = dailyCounts([daysAgo(0), daysAgo(0), daysAgo(2)], 3, NOW);
    expect(series).toEqual([1, 0, 2]);
  });

  it("ignores timestamps outside the window and unparseable values", () => {
    expect(dailyCounts([daysAgo(99), "not-a-date"], 3, NOW)).toEqual([0, 0, 0]);
  });
});

describe("dailyAverages", () => {
  it("averages per day and leaves empty days at zero", () => {
    const series = dailyAverages(
      [
        { timestamp: daysAgo(0), value: 100 },
        { timestamp: daysAgo(0), value: 300 },
        { timestamp: daysAgo(1), value: 50 },
      ],
      3,
      NOW
    );
    expect(series).toEqual([0, 50, 200]);
  });
});

describe("windowTrend", () => {
  it("compares the last 7 days against the 7 before them", () => {
    const timestamps = [daysAgo(1), daysAgo(2), daysAgo(3), daysAgo(8), daysAgo(9)];
    const trend = windowTrend(timestamps, NOW);
    expect(trend.current).toBe(3);
    expect(trend.previous).toBe(2);
    expect(trend.percent).toBeCloseTo(50);
  });
});

describe("median", () => {
  it("handles odd and even lengths and an empty series", () => {
    expect(median([3, 1, 2])).toBe(2);
    expect(median([1, 2, 3, 4])).toBe(2.5);
    expect(median([])).toBeNull();
  });
});

describe("documentMetrics", () => {
  it("counts each pipeline state and identifies the newest document", () => {
    const metrics = documentMetrics(
      [
        doc({ status: "indexed" }),
        doc({ status: "indexed" }),
        doc({ status: "failed" }),
        doc({ status: "embedding" }),
        doc({ filename: "newest.pdf", uploaded_at: daysAgo(0, 23) }),
      ],
      NOW
    );

    expect(metrics.total).toBe(5);
    expect(metrics.indexed).toBe(3);
    expect(metrics.failed).toBe(1);
    expect(metrics.processing).toBe(1);
    expect(metrics.indexedRatio).toBeCloseTo(0.6);
    expect(metrics.newest?.filename).toBe("newest.pdf");
  });

  it("reports a null ratio rather than 0% for an empty corpus", () => {
    expect(documentMetrics([], NOW).indexedRatio).toBeNull();
  });
});

describe("questionMetrics", () => {
  it("counts only retrieval actions, and splits chat from search", () => {
    const metrics = questionMetrics(
      [
        auditEntry({ action: "chat.query" }),
        auditEntry({ action: "search.query" }),
        auditEntry({ action: "document.upload" }),
        auditEntry({ action: "document.delete" }),
      ],
      NOW
    );

    expect(metrics.total).toBe(2);
    expect(metrics.chat).toBe(1);
    expect(metrics.search).toBe(1);
    expect(metrics.today).toBe(2);
  });
});

describe("latencyMetrics", () => {
  it("summarises only timed retrieval actions", () => {
    const metrics = latencyMetrics(
      [
        auditEntry({ action: "chat.query", latency_ms: 1000 }),
        auditEntry({ action: "chat.query", latency_ms: 3000 }),
        auditEntry({ action: "search.query", latency_ms: 200 }),
        // Untimed and non-retrieval entries must not skew the median.
        auditEntry({ action: "chat.query", latency_ms: null }),
        auditEntry({ action: "document.upload", latency_ms: 99_999 }),
      ],
      NOW
    );

    expect(metrics.sampleCount).toBe(3);
    expect(metrics.medianMs).toBe(1000);
    expect(metrics.chatMedianMs).toBe(2000);
    expect(metrics.searchMedianMs).toBe(200);
  });

  it("returns nulls when nothing has been timed", () => {
    const metrics = latencyMetrics([], NOW);
    expect(metrics.medianMs).toBeNull();
    expect(metrics.p95Ms).toBeNull();
    expect(formatDuration(metrics.medianMs)).toBe("—");
  });
});

describe("retrievalMetrics", () => {
  it("treats an empty retrieval as a miss, not an error", () => {
    const metrics = retrievalMetrics(
      [
        auditEntry({ retrieved_chunk_ids: ["a", "b"] }),
        auditEntry({ retrieved_chunk_ids: ["b", "c"] }),
        auditEntry({ retrieved_chunk_ids: [] }),
        auditEntry({ retrieved_chunk_ids: [] }),
      ],
      NOW
    );

    expect(metrics.answered).toBe(2);
    expect(metrics.unanswered).toBe(2);
    expect(metrics.successRatio).toBeCloseTo(0.5);
    // b appears twice but counts once.
    expect(metrics.distinctChunksRetrieved).toBe(3);
    expect(metrics.averageChunksPerAnswer).toBeCloseTo(2);
  });

  it("returns a null ratio when no questions have been asked", () => {
    expect(retrievalMetrics([auditEntry({ action: "document.upload" })], NOW).successRatio).toBeNull();
  });
});

describe("knowledgeBaseMetrics", () => {
  it("totals only the sizes this browser knows about", () => {
    const known = doc({ id: "known", filename: "big.pdf" });
    const unknown = doc({ id: "unknown" });
    const sizes: Record<string, number> = { known: 2048 };

    const metrics = knowledgeBaseMetrics([known, unknown], [], (id) => sizes[id], NOW);

    expect(metrics.documentsTotal).toBe(2);
    expect(metrics.knownSizeCount).toBe(1);
    expect(metrics.knownBytes).toBe(2048);
    expect(metrics.largest).toEqual({ filename: "big.pdf", bytes: 2048 });
  });
});

describe("activityBreakdown", () => {
  it("labels known actions and sorts by frequency", () => {
    const breakdown = activityBreakdown([
      auditEntry({ action: "chat.query" }),
      auditEntry({ action: "chat.query" }),
      auditEntry({ action: "search.query" }),
      auditEntry({ action: "some.future.action" }),
    ]);

    expect(breakdown[0]).toMatchObject({ action: "chat.query", count: 2, label: "Chat answers" });
    // An action the UI has no label for still appears, under its raw name.
    expect(breakdown.map((b) => b.label)).toContain("some.future.action");
  });
});

describe("formatDuration", () => {
  it("switches to seconds above a second", () => {
    expect(formatDuration(842)).toBe("842 ms");
    expect(formatDuration(1284)).toBe("1.28 s");
    expect(formatDuration(null)).toBe("—");
  });
});
