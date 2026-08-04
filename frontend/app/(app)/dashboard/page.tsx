"use client";

import { formatDistanceToNow } from "date-fns";
import { FileTextIcon, MessageSquareIcon, ScrollTextIcon, SparklesIcon } from "lucide-react";
import Link from "next/link";

import { StatCard } from "@/components/dashboard/stat-card";
import { DocumentStatusBadge } from "@/components/documents/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuditLog } from "@/hooks/use-audit-log";
import { useChatSessions } from "@/hooks/use-chat-sessions";
import { useDocuments } from "@/hooks/use-documents";
import { useAuth } from "@/hooks/use-auth";

export default function DashboardPage() {
  const { user } = useAuth();
  const documentsQuery = useDocuments();
  const sessionsQuery = useChatSessions();
  const auditQuery = useAuditLog({ limit: 1000 });

  const documents = documentsQuery.data ?? [];
  const sessions = sessionsQuery.data ?? [];
  const indexedCount = documents.filter((d) => d.status === "indexed").length;

  const recentSessions = [...sessions]
    .sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime())
    .slice(0, 5);
  const recentDocuments = [...documents]
    .sort((a, b) => new Date(b.uploaded_at).getTime() - new Date(a.uploaded_at).getTime())
    .slice(0, 5);

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6 p-4 sm:p-6">
      <div>
        <h1 className="font-heading text-xl font-semibold text-foreground">
          Welcome{user ? `, ${user.email.split("@")[0]}` : ""}
        </h1>
        <p className="text-sm text-muted-foreground">Here&apos;s what&apos;s happening in your knowledge base.</p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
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

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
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
              <p className="py-4 text-center text-sm text-muted-foreground">No conversations yet.</p>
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
              <p className="py-4 text-center text-sm text-muted-foreground">No documents uploaded yet.</p>
            )}
            {recentDocuments.map((doc) => (
              <div key={doc.id} className="flex items-center justify-between gap-2 rounded-lg px-2 py-2 text-sm">
                <span className="truncate text-foreground">{doc.filename}</span>
                <DocumentStatusBadge status={doc.status} />
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
