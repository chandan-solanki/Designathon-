"use client";

import { formatDistanceToNow } from "date-fns";
import { FileTextIcon, MessageSquareIcon, ScrollTextIcon, SparklesIcon } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useMemo } from "react";

import { ActiveUsersCard } from "@/components/dashboard/active-users-card";
import { QuickActions } from "@/components/dashboard/quick-actions";
import { StatCard } from "@/components/dashboard/stat-card";
import { StorageUsageCard } from "@/components/dashboard/storage-usage-card";
import { TopQueriesCard } from "@/components/dashboard/top-queries-card";
import { DocumentStatusBadge } from "@/components/documents/status-badge";
import { AdminGuard } from "@/components/layout/admin-guard";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuditLog } from "@/hooks/use-audit-log";
import { useAuth } from "@/hooks/use-auth";
import { useChatSessions } from "@/hooks/use-chat-sessions";
import { useDocuments } from "@/hooks/use-documents";

// recharts needs the DOM to measure itself (ResponsiveContainer) and isn't
// worth including in the initial bundle for every page — split it out and
// skip SSR for it entirely.
const ActivityChart = dynamic(
  () => import("@/components/dashboard/activity-chart").then((m) => m.ActivityChart),
  { ssr: false, loading: () => <Skeleton className="h-[220px] w-full" /> }
);
const SearchTrendChart = dynamic(
  () => import("@/components/dashboard/search-trend-chart").then((m) => m.SearchTrendChart),
  { ssr: false, loading: () => <Skeleton className="h-[220px] w-full" /> }
);

export default function DashboardPage() {
  const { user } = useAuth();
  const documentsQuery = useDocuments();
  const sessionsQuery = useChatSessions();
  const auditQuery = useAuditLog({ limit: 1000 });

  const documents = useMemo(() => documentsQuery.data ?? [], [documentsQuery.data]);
  const sessions = useMemo(() => sessionsQuery.data ?? [], [sessionsQuery.data]);
  const indexedCount = useMemo(() => documents.filter((d) => d.status === "indexed").length, [documents]);

  const recentSessions = useMemo(
    () => [...sessions].sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()).slice(0, 5),
    [sessions]
  );
  const recentDocuments = useMemo(
    () => [...documents].sort((a, b) => new Date(b.uploaded_at).getTime() - new Date(a.uploaded_at).getTime()).slice(0, 5),
    [documents]
  );
  const recentActivity = useMemo(
    () =>
      [...(auditQuery.data ?? [])]
        .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
        .slice(0, 5),
    [auditQuery.data]
  );

  const hasAnyError = documentsQuery.isError || sessionsQuery.isError || auditQuery.isError;

  return (
    <AdminGuard>
      <div className="mx-auto flex max-w-5xl flex-col gap-6 p-4 sm:p-6">
        <div>
          <h1 className="font-heading text-display text-foreground">
            Welcome{user ? `, ${user.email.split("@")[0]}` : ""}
          </h1>
          <p className="text-sm text-muted-foreground">Here&apos;s what&apos;s happening in your knowledge base.</p>
        </div>

        {hasAnyError && (
          <ErrorState
            error={documentsQuery.error ?? sessionsQuery.error ?? auditQuery.error}
            onRetry={() => {
              documentsQuery.refetch();
              sessionsQuery.refetch();
              auditQuery.refetch();
            }}
          />
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            label="Documents Uploaded"
            value={documents.length}
            icon={FileTextIcon}
            isLoading={documentsQuery.isLoading}
          />
          <StatCard label="Indexed Documents" value={indexedCount} icon={SparklesIcon} isLoading={documentsQuery.isLoading} />
          <StatCard
            label="Chat Sessions"
            value={sessions.length}
            icon={MessageSquareIcon}
            isLoading={sessionsQuery.isLoading}
          />
          <StatCard
            label="Audit Entries"
            value={auditQuery.data?.length ?? 0}
            icon={ScrollTextIcon}
            isLoading={auditQuery.isLoading}
          />
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Card className="gap-3 lg:col-span-2">
            <CardHeader>
              <CardTitle>Activity, last 14 days</CardTitle>
            </CardHeader>
            <CardContent>
              {documentsQuery.isLoading || sessionsQuery.isLoading ? (
                <Skeleton className="h-[220px] w-full" />
              ) : (
                <ActivityChart sessions={sessions} documents={documents} />
              )}
            </CardContent>
          </Card>

          <Card className="gap-3">
            <CardHeader>
              <CardTitle>Quick actions</CardTitle>
            </CardHeader>
            <CardContent>
              <QuickActions />
            </CardContent>
          </Card>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Card className="gap-3 lg:col-span-2">
            <CardHeader>
              <CardTitle>Search &amp; chat volume, last 14 days</CardTitle>
            </CardHeader>
            <CardContent>
              {auditQuery.isLoading ? <Skeleton className="h-[220px] w-full" /> : <SearchTrendChart entries={auditQuery.data ?? []} />}
            </CardContent>
          </Card>

          <Card className="gap-3">
            <CardHeader>
              <CardTitle>Storage usage</CardTitle>
            </CardHeader>
            <CardContent>
              {documentsQuery.isLoading ? <Skeleton className="h-9 w-full" /> : <StorageUsageCard documents={documents} />}
            </CardContent>
          </Card>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card className="gap-3">
            <CardHeader>
              <CardTitle>Top queries</CardTitle>
            </CardHeader>
            <CardContent>
              {auditQuery.isLoading ? (
                <Skeleton className="h-24 w-full" />
              ) : (
                <TopQueriesCard entries={auditQuery.data ?? []} />
              )}
            </CardContent>
          </Card>

          <Card className="gap-3">
            <CardHeader>
              <CardTitle>Most active users</CardTitle>
            </CardHeader>
            <CardContent>
              {auditQuery.isLoading ? (
                <Skeleton className="h-24 w-full" />
              ) : (
                <ActiveUsersCard entries={auditQuery.data ?? []} />
              )}
            </CardContent>
          </Card>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Card className="gap-3">
            <CardHeader>
              <CardTitle>Recent Sessions</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-1">
              {sessionsQuery.isLoading && (
                <>
                  <Skeleton className="h-9 w-full" />
                  <Skeleton className="h-9 w-full" />
                </>
              )}
              {!sessionsQuery.isLoading && recentSessions.length === 0 && (
                <EmptyState
                  icon={MessageSquareIcon}
                  title="No conversations yet"
                  action={{ label: "Start a chat", href: "/chat" }}
                  className="py-6"
                />
              )}
              {recentSessions.map((session) => (
                <Link
                  key={session.id}
                  href={`/chat/${session.id}`}
                  className="flex items-center justify-between rounded-lg px-2 py-2 text-sm transition-colors hover:bg-muted"
                >
                  <span className="truncate text-foreground">{session.title || "Untitled conversation"}</span>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {formatDistanceToNow(new Date(session.updated_at), { addSuffix: true })}
                  </span>
                </Link>
              ))}
            </CardContent>
          </Card>

          <Card className="gap-3">
            <CardHeader>
              <CardTitle>Recently Uploaded Documents</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-1">
              {documentsQuery.isLoading && (
                <>
                  <Skeleton className="h-9 w-full" />
                  <Skeleton className="h-9 w-full" />
                </>
              )}
              {!documentsQuery.isLoading && recentDocuments.length === 0 && (
                <EmptyState
                  icon={FileTextIcon}
                  title="No documents yet"
                  action={{ label: "Upload document", href: "/documents?upload=1" }}
                  className="py-6"
                />
              )}
              {recentDocuments.map((doc) => (
                <div key={doc.id} className="flex items-center justify-between gap-2 rounded-lg px-2 py-2 text-sm">
                  <span className="truncate text-foreground">{doc.filename}</span>
                  <DocumentStatusBadge status={doc.status} />
                </div>
              ))}
            </CardContent>
          </Card>

          <Card className="gap-3">
            <CardHeader>
              <CardTitle>Recent Activity</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-1">
              {auditQuery.isLoading && (
                <>
                  <Skeleton className="h-9 w-full" />
                  <Skeleton className="h-9 w-full" />
                </>
              )}
              {!auditQuery.isLoading && recentActivity.length === 0 && (
                <EmptyState icon={ScrollTextIcon} title="No activity yet" className="py-6" />
              )}
              {recentActivity.map((entry) => (
                <div key={entry.id} className="flex items-center justify-between gap-2 rounded-lg px-2 py-2 text-sm">
                  <div className="flex min-w-0 items-center gap-2">
                    <Badge variant="outline" className="shrink-0">
                      {entry.action}
                    </Badge>
                    <span className="truncate text-xs text-muted-foreground">{entry.user_id}</span>
                  </div>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {formatDistanceToNow(new Date(entry.timestamp), { addSuffix: true })}
                  </span>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </AdminGuard>
  );
}
