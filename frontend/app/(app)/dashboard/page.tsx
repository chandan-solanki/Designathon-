"use client";

import { m } from "framer-motion";
import { ClockIcon, FileTextIcon, MessagesSquareIcon, ShieldCheckIcon } from "lucide-react";
import dynamic from "next/dynamic";
import { useCallback, useId, useMemo } from "react";

import { ActiveUsersCard } from "@/components/dashboard/active-users-card";
import { ActivityTimeline } from "@/components/dashboard/activity-timeline";
import { DashboardEmptyState } from "@/components/dashboard/dashboard-empty-state";
import { DashboardHeader, type SystemStatus } from "@/components/dashboard/dashboard-header";
import { KnowledgeBaseCard } from "@/components/dashboard/knowledge-base-card";
import { MetricCard, type MetricTone } from "@/components/dashboard/metric-card";
import { QuickActions } from "@/components/dashboard/quick-actions";
import { ServiceStatusPanel, type ServiceHealth } from "@/components/dashboard/service-status-panel";
import { TopQueriesCard } from "@/components/dashboard/top-queries-card";
import { AdminGuard } from "@/components/layout/admin-guard";
import { ErrorState } from "@/components/ui/error-state";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuditLog } from "@/hooks/use-audit-log";
import { useChatSessions } from "@/hooks/use-chat-sessions";
import { useDocuments } from "@/hooks/use-documents";
import { useHealth } from "@/hooks/use-health";
import {
  activeUserCount,
  activityBreakdown,
  formatDuration,
  knowledgeBaseMetrics,
  latencyMetrics,
  questionMetrics,
  documentMetrics as toDocumentMetrics,
  retrievalMetrics as toRetrievalMetrics,
} from "@/lib/dashboard-metrics";
import { getDocumentSize } from "@/lib/document-size-cache";
import { staggerContainer, staggerItem } from "@/lib/motion";
import { cn } from "@/lib/utils";

// recharts measures itself against the DOM and is by far the heaviest thing on
// this page, so all four charts stay out of the initial bundle and off the
// server. The sparklines in the metric cards are hand-rolled SVG and ship
// eagerly — they are above the fold and must not pop in.
//
// Each options object is written out in full rather than built by a helper:
// next/dynamic is compiled by SWC, which requires an object *literal* at the
// call site and fails the build with "next/dynamic options must be an object
// literal" otherwise. Neither tsc nor ESLint catches that.
// All four resolve the same module (components/dashboard/charts), so they share
// one lazy chunk rather than pulling four that each depend on recharts.
const QuestionsAreaChart = dynamic(
  () => import("@/components/dashboard/charts").then((m) => m.QuestionsAreaChart),
  { ssr: false, loading: () => <Skeleton className="h-60 w-full" /> }
);
const ResponseTimeChart = dynamic(
  () => import("@/components/dashboard/charts").then((m) => m.ResponseTimeChart),
  { ssr: false, loading: () => <Skeleton className="h-60 w-full" /> }
);
const RetrievalSuccessChart = dynamic(
  () => import("@/components/dashboard/charts").then((m) => m.RetrievalSuccessChart),
  { ssr: false, loading: () => <Skeleton className="h-50 w-full" /> }
);
const ActivityDonutChart = dynamic(
  () => import("@/components/dashboard/charts").then((m) => m.ActivityDonutChart),
  { ssr: false, loading: () => <Skeleton className="h-47.5 w-full" /> }
);

function Panel({
  title,
  description,
  children,
  className,
}: {
  title: string;
  description?: string;
  children: React.ReactNode;
  className?: string;
}) {
  // A <section> is only exposed as a landmark when it has an accessible name,
  // so each panel points at its own heading.
  const headingId = useId();

  return (
    <section
      aria-labelledby={headingId}
      className={cn(
        "flex flex-col gap-4 rounded-2xl bg-card p-5 ring-1 ring-foreground/8 dark:ring-foreground/12",
        className
      )}
    >
      <div className="flex flex-col gap-0.5">
        <h2 id={headingId} className="font-heading text-card-title text-foreground">
          {title}
        </h2>
        {description && <p className="text-label-sm text-muted-foreground">{description}</p>}
      </div>
      {children}
    </section>
  );
}

/** Factual bands, not grades — "Excellent" would be meaningless when the same
 *  page runs against a 3B local model and against Azure OpenAI. */
function latencyStatus(medianMs: number | null): { label: string; tone: MetricTone } | undefined {
  if (medianMs === null) return undefined;
  if (medianMs < 2_000) return { label: "Fast", tone: "positive" };
  if (medianMs < 10_000) return { label: "Moderate", tone: "neutral" };
  return { label: "Slow", tone: "warning" };
}

export default function DashboardPage() {
  const documentsQuery = useDocuments();
  const sessionsQuery = useChatSessions();
  const auditQuery = useAuditLog({ limit: 1000 });
  const healthQuery = useHealth();

  const documents = useMemo(() => documentsQuery.data ?? [], [documentsQuery.data]);
  const sessions = useMemo(() => sessionsQuery.data ?? [], [sessionsQuery.data]);
  const auditEntries = useMemo(() => auditQuery.data?.entries ?? [], [auditQuery.data]);

  // Every derived figure recomputes only when its source query settles.
  const docs = useMemo(() => toDocumentMetrics(documents), [documents]);
  const questions = useMemo(() => questionMetrics(auditEntries), [auditEntries]);
  const latency = useMemo(() => latencyMetrics(auditEntries), [auditEntries]);
  const retrieval = useMemo(() => toRetrievalMetrics(auditEntries), [auditEntries]);
  const breakdown = useMemo(() => activityBreakdown(auditEntries), [auditEntries]);
  const activeUsers = useMemo(() => activeUserCount(auditEntries), [auditEntries]);
  const knowledgeBase = useMemo(
    () => knowledgeBaseMetrics(documents, auditEntries, getDocumentSize),
    [documents, auditEntries]
  );
  const recentActivity = useMemo(
    () =>
      [...auditEntries]
        .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
        .slice(0, 6),
    [auditEntries]
  );

  const systemStatus: SystemStatus = healthQuery.isLoading
    ? "unknown"
    : !healthQuery.reachable
      ? "offline"
      : healthQuery.healthy
        ? "operational"
        : "degraded";

  const serviceHealth: ServiceHealth =
    systemStatus === "operational"
      ? "operational"
      : systemStatus === "degraded"
        ? "not-configured"
        : systemStatus === "offline"
          ? "unreachable"
          : "unknown";

  // Only two capabilities sit on a path the backend actually times, so only
  // those two get a number — see lib/dashboard-metrics.ts.
  const observedLatency = useMemo(
    () => ({ generation: latency.chatMedianMs, retrieval: latency.searchMedianMs }),
    [latency.chatMedianMs, latency.searchMedianMs]
  );

  const lastUpdated = useMemo(() => {
    const stamps = [
      documentsQuery.dataUpdatedAt,
      sessionsQuery.dataUpdatedAt,
      auditQuery.dataUpdatedAt,
    ].filter((value) => value > 0);
    return stamps.length === 0 ? null : new Date(Math.max(...stamps));
  }, [documentsQuery.dataUpdatedAt, sessionsQuery.dataUpdatedAt, auditQuery.dataUpdatedAt]);

  const handleRefresh = useCallback(() => {
    documentsQuery.refetch();
    sessionsQuery.refetch();
    auditQuery.refetch();
    healthQuery.refetch();
  }, [documentsQuery, sessionsQuery, auditQuery, healthQuery]);

  const isRefreshing =
    documentsQuery.isFetching || sessionsQuery.isFetching || auditQuery.isFetching || healthQuery.isFetching;
  const hasAnyError = documentsQuery.isError || sessionsQuery.isError || auditQuery.isError;
  const isInitialLoad = documentsQuery.isLoading || auditQuery.isLoading;
  const isEmpty = !isInitialLoad && !hasAnyError && documents.length === 0 && auditEntries.length === 0;

  return (
    <AdminGuard>
      <div className="mx-auto flex w-full max-w-350 flex-col gap-8 p-4 sm:p-6 lg:p-8">
        <DashboardHeader
          status={systemStatus}
          lastUpdated={lastUpdated}
          onRefresh={handleRefresh}
          isRefreshing={isRefreshing}
        />

        {hasAnyError && (
          <ErrorState
            error={documentsQuery.error ?? sessionsQuery.error ?? auditQuery.error}
            onRetry={handleRefresh}
          />
        )}

        <QuickActions />

        {isEmpty ? (
          <DashboardEmptyState />
        ) : (
          <>
            <m.div
              variants={staggerContainer}
              initial="hidden"
              animate="visible"
              className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
            >
              <m.div variants={staggerItem}>
                <MetricCard
                  label="Documents"
                  value={docs.total}
                  format={(v) => Math.round(v).toLocaleString()}
                  icon={FileTextIcon}
                  trend={docs.trend}
                  series={docs.series}
                  isLoading={documentsQuery.isLoading}
                  caption={docs.processing > 0 ? `${docs.processing} still processing` : undefined}
                  status={
                    docs.total === 0
                      ? undefined
                      : docs.failed > 0
                        ? { label: `${docs.failed} failed`, tone: "critical" }
                        : { label: "Indexed", tone: "positive" }
                  }
                />
              </m.div>

              <m.div variants={staggerItem}>
                <MetricCard
                  label="Questions today"
                  value={questions.today}
                  format={(v) => Math.round(v).toLocaleString()}
                  icon={MessagesSquareIcon}
                  trend={questions.trend}
                  series={questions.series}
                  isLoading={auditQuery.isLoading}
                  caption={`${questions.total.toLocaleString()} all time · ${sessions.length.toLocaleString()} conversation${sessions.length === 1 ? "" : "s"}`}
                  status={
                    questions.today > 0
                      ? { label: "Live", tone: "positive" }
                      : { label: "Idle", tone: "neutral" }
                  }
                />
              </m.div>

              <m.div variants={staggerItem}>
                <MetricCard
                  label="Median response"
                  value={latency.medianMs}
                  format={(v) => formatDuration(v)}
                  icon={ClockIcon}
                  trend={latency.trend}
                  lowerIsBetter
                  series={latency.series}
                  isLoading={auditQuery.isLoading}
                  caption={
                    latency.sampleCount === 0
                      ? "No timed queries yet"
                      : `p95 ${formatDuration(latency.p95Ms)} · ${latency.sampleCount.toLocaleString()} samples`
                  }
                  status={latencyStatus(latency.medianMs)}
                />
              </m.div>

              <m.div variants={staggerItem}>
                <MetricCard
                  label="Retrieval success"
                  value={retrieval.successRatio === null ? null : retrieval.successRatio * 100}
                  format={(v) => `${v.toFixed(1)}%`}
                  icon={ShieldCheckIcon}
                  trend={retrieval.trend}
                  series={retrieval.series}
                  isLoading={auditQuery.isLoading}
                  caption={
                    retrieval.successRatio === null
                      ? "No questions asked yet"
                      : `${retrieval.answered.toLocaleString()} answered · ${retrieval.unanswered.toLocaleString()} found nothing`
                  }
                  status={
                    retrieval.successRatio === null
                      ? undefined
                      : retrieval.successRatio >= 0.9
                        ? { label: "Healthy", tone: "positive" }
                        : retrieval.successRatio >= 0.7
                          ? { label: "Mixed", tone: "neutral" }
                          : { label: "Low", tone: "warning" }
                  }
                />
              </m.div>
            </m.div>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-6 lg:grid-cols-12">
              <Panel
                title="Questions per day"
                description="Chat answers and searches, last 14 days"
                className="md:col-span-6 lg:col-span-8"
              >
                {auditQuery.isLoading ? (
                  <Skeleton className="h-60 w-full" />
                ) : (
                  <QuestionsAreaChart chat={questions.split.chat} search={questions.split.search} />
                )}
              </Panel>

              <Panel
                title="Activity mix"
                description="Every recorded audit event by type"
                className="md:col-span-6 lg:col-span-4"
              >
                {auditQuery.isLoading ? (
                  <Skeleton className="h-47.5 w-full" />
                ) : (
                  <ActivityDonutChart breakdown={breakdown} />
                )}
              </Panel>

              <Panel
                title="Response time"
                description="Mean end-to-end latency per day, from the audit log"
                className="md:col-span-6 lg:col-span-6"
              >
                {auditQuery.isLoading ? (
                  <Skeleton className="h-60 w-full" />
                ) : (
                  <ResponseTimeChart series={latency.series} />
                )}
              </Panel>

              <Panel
                title="Retrieval success"
                description="Share of questions that matched at least one chunk"
                className="md:col-span-6 lg:col-span-6"
              >
                {auditQuery.isLoading ? (
                  <Skeleton className="h-50 w-full" />
                ) : (
                  <RetrievalSuccessChart series={retrieval.series} average={retrieval.successRatio} />
                )}
              </Panel>

              <div className="md:col-span-6 lg:col-span-7">
                <KnowledgeBaseCard metrics={knowledgeBase} isLoading={documentsQuery.isLoading} />
              </div>

              <div className="md:col-span-6 lg:col-span-5">
                <ServiceStatusPanel
                  health={serviceHealth}
                  detail={healthQuery.data?.detail}
                  observedLatency={observedLatency}
                />
              </div>

              <Panel
                title="Recent activity"
                description="Newest first, across every user"
                className="md:col-span-6 lg:col-span-5"
              >
                <ActivityTimeline entries={recentActivity} isLoading={auditQuery.isLoading} />
              </Panel>

              <Panel
                title="Top queries"
                description="Most repeated questions org-wide"
                className="md:col-span-3 lg:col-span-4"
              >
                {auditQuery.isLoading ? (
                  <Skeleton className="h-32 w-full" />
                ) : (
                  <TopQueriesCard entries={auditEntries} />
                )}
              </Panel>

              <Panel
                title="Most active users"
                description={`${activeUsers} active in the last 7 days`}
                className="md:col-span-3 lg:col-span-3"
              >
                {auditQuery.isLoading ? (
                  <Skeleton className="h-32 w-full" />
                ) : (
                  <ActiveUsersCard entries={auditEntries} />
                )}
              </Panel>
            </div>
          </>
        )}
      </div>
    </AdminGuard>
  );
}
