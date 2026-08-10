// Every number the dashboard renders is computed here, from data the API
// actually returns. Kept as pure functions (no hooks, no fetching) so the
// page can memoize them and so they can be unit-tested directly.
//
// WHAT IS NOT HERE, AND WHY — the dashboard deliberately shows no metric it
// cannot derive from a real response:
//   • Per-service Azure latency/uptime. GET /health returns
//     {status, providers_configured, detail} — one boolean for the whole
//     container. There is no per-service telemetry to read.
//   • "Most referenced documents". Audit entries carry retrieved_chunk_ids,
//     but a chunk id is a bare uuid4 (backend chunking_service.py) with no
//     document reference, so chunk ids cannot be attributed to documents
//     client-side.
//   • Total indexed chunks / average chunk size. Never exposed by any endpoint.
//   • ACL-tag and content-type breakdowns. GET /documents returns
//     DocumentSummary — id, filename, status, uploaded_at only.
// See docs/API_REFERENCE.md. Adding any of these means changing the API,
// which this sprint does not do.

import { startOfDay } from "date-fns";

import type { AuditEntry } from "@/types/audit";
import type { ChatSession } from "@/types/chat";
import type { DocumentSummary } from "@/types/document";

const MS_PER_DAY = 86_400_000;

/** Days plotted in the sparklines and the daily charts. */
export const SPARKLINE_DAYS = 14;
/** Window compared against the immediately preceding window for trends. */
export const TREND_WINDOW_DAYS = 7;

export const CHAT_ACTION = "chat.query";
export const SEARCH_ACTION = "search.query";

/** The two actions that run the retrieval pipeline, so the only two whose
 *  latency and retrieved-chunk counts mean anything. Document actions
 *  (upload/delete/reindex) are logged too but measure something else. */
const RETRIEVAL_ACTIONS: ReadonlySet<string> = new Set([CHAT_ACTION, SEARCH_ACTION]);

export type TrendDirection = "up" | "down" | "flat";

export interface Trend {
  /** Percent change against the preceding window, or `null` when that window
   *  was empty — a change from zero has no defined percentage, and rendering
   *  "+100%" there would be an invented figure. */
  percent: number | null;
  direction: TrendDirection;
  /** Preceding window had no activity, so this is a first appearance. */
  isNew: boolean;
  current: number;
  previous: number;
}

export function computeTrend(current: number, previous: number): Trend {
  if (previous === 0) {
    return {
      percent: null,
      direction: current > 0 ? "up" : "flat",
      isNew: current > 0,
      current,
      previous,
    };
  }
  const percent = ((current - previous) / previous) * 100;
  return {
    percent,
    direction: percent > 0.5 ? "up" : percent < -0.5 ? "down" : "flat",
    isNew: false,
    current,
    previous,
  };
}

function dayIndexFrom(reference: number, iso: string): number | null {
  const parsed = new Date(iso).getTime();
  if (Number.isNaN(parsed)) return null;
  // startOfDay on both sides keeps this correct across DST shifts, where a
  // raw millisecond division would drift by an hour and misbucket entries
  // near midnight.
  return Math.round((reference - startOfDay(parsed).getTime()) / MS_PER_DAY);
}

/** Counts per calendar day, oldest first, length `days`, ending today. */
export function dailyCounts(timestamps: string[], days: number, now: Date = new Date()): number[] {
  const buckets = new Array<number>(days).fill(0);
  const reference = startOfDay(now).getTime();
  for (const iso of timestamps) {
    const daysAgo = dayIndexFrom(reference, iso);
    if (daysAgo === null || daysAgo < 0 || daysAgo >= days) continue;
    buckets[days - 1 - daysAgo] += 1;
  }
  return buckets;
}

/** Mean of a numeric series per calendar day; days with no samples are 0. */
export function dailyAverages(
  samples: { timestamp: string; value: number }[],
  days: number,
  now: Date = new Date()
): number[] {
  const totals = new Array<number>(days).fill(0);
  const counts = new Array<number>(days).fill(0);
  const reference = startOfDay(now).getTime();
  for (const { timestamp, value } of samples) {
    const daysAgo = dayIndexFrom(reference, timestamp);
    if (daysAgo === null || daysAgo < 0 || daysAgo >= days) continue;
    const slot = days - 1 - daysAgo;
    totals[slot] += value;
    counts[slot] += 1;
  }
  return totals.map((total, i) => (counts[i] === 0 ? 0 : total / counts[i]));
}

function countWithin(timestamps: string[], fromDaysAgo: number, toDaysAgo: number, now: Date): number {
  const reference = startOfDay(now).getTime();
  let count = 0;
  for (const iso of timestamps) {
    const daysAgo = dayIndexFrom(reference, iso);
    if (daysAgo === null) continue;
    if (daysAgo >= fromDaysAgo && daysAgo < toDaysAgo) count += 1;
  }
  return count;
}

/** Week-over-week trend: the last 7 days against the 7 before them. */
export function windowTrend(timestamps: string[], now: Date = new Date()): Trend {
  return computeTrend(
    countWithin(timestamps, 0, TREND_WINDOW_DAYS, now),
    countWithin(timestamps, TREND_WINDOW_DAYS, TREND_WINDOW_DAYS * 2, now)
  );
}

export function median(values: number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0 ? (sorted[mid - 1] + sorted[mid]) / 2 : sorted[mid];
}

// ---------------------------------------------------------------------------
// Documents
// ---------------------------------------------------------------------------

export interface DocumentMetrics {
  total: number;
  indexed: number;
  failed: number;
  processing: number;
  /** Share of documents that reached `indexed`, 0–1. `null` when there are none. */
  indexedRatio: number | null;
  trend: Trend;
  series: number[];
  newest: DocumentSummary | null;
  lastUploadedAt: string | null;
}

export function documentMetrics(documents: DocumentSummary[], now: Date = new Date()): DocumentMetrics {
  let indexed = 0;
  let failed = 0;
  for (const doc of documents) {
    if (doc.status === "indexed") indexed += 1;
    else if (doc.status === "failed") failed += 1;
  }
  const uploadedAt = documents.map((d) => d.uploaded_at);
  const newest = documents.reduce<DocumentSummary | null>(
    (best, doc) =>
      best === null || new Date(doc.uploaded_at).getTime() > new Date(best.uploaded_at).getTime() ? doc : best,
    null
  );

  return {
    total: documents.length,
    indexed,
    failed,
    processing: documents.length - indexed - failed,
    indexedRatio: documents.length === 0 ? null : indexed / documents.length,
    trend: windowTrend(uploadedAt, now),
    series: dailyCounts(uploadedAt, SPARKLINE_DAYS, now),
    newest,
    lastUploadedAt: newest?.uploaded_at ?? null,
  };
}

// ---------------------------------------------------------------------------
// Questions (chat + search)
// ---------------------------------------------------------------------------

export interface QuestionMetrics {
  total: number;
  today: number;
  chat: number;
  search: number;
  trend: Trend;
  series: number[];
  /** Daily chat/search split for the stacked area chart, oldest first. */
  split: { chat: number[]; search: number[] };
}

export function questionMetrics(entries: AuditEntry[], now: Date = new Date()): QuestionMetrics {
  const questions = entries.filter((e) => RETRIEVAL_ACTIONS.has(e.action));
  const chat = questions.filter((e) => e.action === CHAT_ACTION);
  const search = questions.filter((e) => e.action === SEARCH_ACTION);
  const timestamps = questions.map((e) => e.timestamp);

  return {
    total: questions.length,
    today: countWithin(timestamps, 0, 1, now),
    chat: chat.length,
    search: search.length,
    trend: windowTrend(timestamps, now),
    series: dailyCounts(timestamps, SPARKLINE_DAYS, now),
    split: {
      chat: dailyCounts(
        chat.map((e) => e.timestamp),
        SPARKLINE_DAYS,
        now
      ),
      search: dailyCounts(
        search.map((e) => e.timestamp),
        SPARKLINE_DAYS,
        now
      ),
    },
  };
}

// ---------------------------------------------------------------------------
// Latency — measured end to end by the backend and stored on every audit entry
// ---------------------------------------------------------------------------

export interface LatencyMetrics {
  /** Median over all retrieval actions, in ms. `null` when nothing recorded. */
  medianMs: number | null;
  p95Ms: number | null;
  /** Median restricted to chat turns — includes generation. */
  chatMedianMs: number | null;
  /** Median restricted to searches — retrieval only, no generation. */
  searchMedianMs: number | null;
  /** Falling latency is an improvement, so `direction` is inverted for display. */
  trend: Trend;
  series: number[];
  sampleCount: number;
}

function latencySamples(entries: AuditEntry[], action?: string): { timestamp: string; value: number }[] {
  return entries
    .filter((e) => RETRIEVAL_ACTIONS.has(e.action) && (action === undefined || e.action === action))
    .filter((e): e is AuditEntry & { latency_ms: number } => typeof e.latency_ms === "number")
    .map((e) => ({ timestamp: e.timestamp, value: e.latency_ms }));
}

export function latencyMetrics(entries: AuditEntry[], now: Date = new Date()): LatencyMetrics {
  const all = latencySamples(entries);
  const values = all.map((s) => s.value);
  const sorted = [...values].sort((a, b) => a - b);

  const reference = startOfDay(now).getTime();
  const inWindow = (fromDaysAgo: number, toDaysAgo: number) =>
    all.filter((s) => {
      const daysAgo = dayIndexFrom(reference, s.timestamp);
      return daysAgo !== null && daysAgo >= fromDaysAgo && daysAgo < toDaysAgo;
    });

  const current = median(inWindow(0, TREND_WINDOW_DAYS).map((s) => s.value)) ?? 0;
  const previous = median(inWindow(TREND_WINDOW_DAYS, TREND_WINDOW_DAYS * 2).map((s) => s.value)) ?? 0;

  return {
    medianMs: median(values),
    p95Ms: sorted.length === 0 ? null : sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95))],
    chatMedianMs: median(latencySamples(entries, CHAT_ACTION).map((s) => s.value)),
    searchMedianMs: median(latencySamples(entries, SEARCH_ACTION).map((s) => s.value)),
    trend: computeTrend(current, previous),
    series: dailyAverages(all, SPARKLINE_DAYS, now),
    sampleCount: all.length,
  };
}

// ---------------------------------------------------------------------------
// Retrieval effectiveness
// ---------------------------------------------------------------------------

export interface RetrievalMetrics {
  /** Share of questions that retrieved at least one chunk, 0–1. A miss here
   *  is the system correctly declining to answer, not an error. */
  successRatio: number | null;
  answered: number;
  unanswered: number;
  /** Distinct chunk ids ever returned — a floor on how much of the corpus is
   *  actually reachable. Not the total number of indexed chunks, which no
   *  endpoint exposes. */
  distinctChunksRetrieved: number;
  averageChunksPerAnswer: number | null;
  trend: Trend;
  series: number[];
}

export function retrievalMetrics(entries: AuditEntry[], now: Date = new Date()): RetrievalMetrics {
  const questions = entries.filter((e) => RETRIEVAL_ACTIONS.has(e.action));
  const answered = questions.filter((e) => e.retrieved_chunk_ids.length > 0);

  const distinct = new Set<string>();
  let chunkTotal = 0;
  for (const entry of answered) {
    chunkTotal += entry.retrieved_chunk_ids.length;
    for (const id of entry.retrieved_chunk_ids) distinct.add(id);
  }

  const reference = startOfDay(now).getTime();
  const ratioWithin = (fromDaysAgo: number, toDaysAgo: number): number => {
    const window = questions.filter((e) => {
      const daysAgo = dayIndexFrom(reference, e.timestamp);
      return daysAgo !== null && daysAgo >= fromDaysAgo && daysAgo < toDaysAgo;
    });
    if (window.length === 0) return 0;
    return (window.filter((e) => e.retrieved_chunk_ids.length > 0).length / window.length) * 100;
  };

  // Daily success rate as a percentage, for the sparkline.
  const perDayTotal = dailyCounts(
    questions.map((e) => e.timestamp),
    SPARKLINE_DAYS,
    now
  );
  const perDayAnswered = dailyCounts(
    answered.map((e) => e.timestamp),
    SPARKLINE_DAYS,
    now
  );

  return {
    successRatio: questions.length === 0 ? null : answered.length / questions.length,
    answered: answered.length,
    unanswered: questions.length - answered.length,
    distinctChunksRetrieved: distinct.size,
    averageChunksPerAnswer: answered.length === 0 ? null : chunkTotal / answered.length,
    trend: computeTrend(ratioWithin(0, TREND_WINDOW_DAYS), ratioWithin(TREND_WINDOW_DAYS, TREND_WINDOW_DAYS * 2)),
    series: perDayTotal.map((total, i) => (total === 0 ? 0 : (perDayAnswered[i] / total) * 100)),
  };
}

// ---------------------------------------------------------------------------
// Knowledge base
// ---------------------------------------------------------------------------

export interface KnowledgeBaseMetrics {
  documentsIndexed: number;
  documentsTotal: number;
  indexedRatio: number | null;
  failed: number;
  processing: number;
  distinctChunksRetrieved: number;
  averageChunksPerAnswer: number | null;
  /** Sum of sizes known to this browser only — see lib/document-size-cache.ts. */
  knownBytes: number;
  knownSizeCount: number;
  largest: { filename: string; bytes: number } | null;
  newest: DocumentSummary | null;
  lastUploadedAt: string | null;
}

export function knowledgeBaseMetrics(
  documents: DocumentSummary[],
  entries: AuditEntry[],
  sizeOf: (documentId: string) => number | undefined,
  now: Date = new Date()
): KnowledgeBaseMetrics {
  const docs = documentMetrics(documents, now);
  const retrieval = retrievalMetrics(entries, now);

  let knownBytes = 0;
  let knownSizeCount = 0;
  let largest: { filename: string; bytes: number } | null = null;
  for (const doc of documents) {
    const bytes = sizeOf(doc.id);
    if (bytes === undefined) continue;
    knownBytes += bytes;
    knownSizeCount += 1;
    if (largest === null || bytes > largest.bytes) largest = { filename: doc.filename, bytes };
  }

  return {
    documentsIndexed: docs.indexed,
    documentsTotal: docs.total,
    indexedRatio: docs.indexedRatio,
    failed: docs.failed,
    processing: docs.processing,
    distinctChunksRetrieved: retrieval.distinctChunksRetrieved,
    averageChunksPerAnswer: retrieval.averageChunksPerAnswer,
    knownBytes,
    knownSizeCount,
    largest,
    newest: docs.newest,
    lastUploadedAt: docs.lastUploadedAt,
  };
}

// ---------------------------------------------------------------------------
// Activity distribution + engagement
// ---------------------------------------------------------------------------

export interface ActivityBreakdown {
  label: string;
  action: string;
  count: number;
}

const ACTION_LABELS: Record<string, string> = {
  "chat.query": "Chat answers",
  "search.query": "Searches",
  "document.upload": "Uploads",
  "document.reindex": "Reindexes",
  "document.delete": "Deletions",
};

export function activityBreakdown(entries: AuditEntry[]): ActivityBreakdown[] {
  const counts = new Map<string, number>();
  for (const entry of entries) {
    counts.set(entry.action, (counts.get(entry.action) ?? 0) + 1);
  }
  return [...counts.entries()]
    .map(([action, count]) => ({ action, count, label: ACTION_LABELS[action] ?? action }))
    .sort((a, b) => b.count - a.count);
}

export function activeUserCount(entries: AuditEntry[], now: Date = new Date()): number {
  const reference = startOfDay(now).getTime();
  const users = new Set<string>();
  for (const entry of entries) {
    const daysAgo = dayIndexFrom(reference, entry.timestamp);
    if (daysAgo !== null && daysAgo >= 0 && daysAgo < TREND_WINDOW_DAYS) users.add(entry.user_id);
  }
  return users.size;
}

export function sessionMetrics(sessions: ChatSession[], now: Date = new Date()) {
  const created = sessions.map((s) => s.created_at);
  return {
    total: sessions.length,
    trend: windowTrend(created, now),
    series: dailyCounts(created, SPARKLINE_DAYS, now),
  };
}

// ---------------------------------------------------------------------------
// Formatting helpers shared by the cards
// ---------------------------------------------------------------------------

export function formatDuration(ms: number | null): string {
  if (ms === null) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export function formatPercent(ratio: number | null, fractionDigits = 1): string {
  if (ratio === null) return "—";
  return `${(ratio * 100).toFixed(fractionDigits)}%`;
}

export function formatTrend(trend: Trend): string {
  if (trend.percent === null) return trend.isNew ? "New" : "No change";
  const rounded = Math.abs(trend.percent) < 0.5 ? 0 : Math.round(trend.percent);
  if (rounded === 0) return "0%";
  return `${rounded > 0 ? "+" : ""}${rounded}%`;
}
