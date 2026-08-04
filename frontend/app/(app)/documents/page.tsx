"use client";

import { format } from "date-fns";
import {
  ArrowDownIcon,
  ArrowUpDownIcon,
  ArrowUpIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  EyeIcon,
  FileTextIcon,
  MoreHorizontalIcon,
  RefreshCwIcon,
  SearchIcon,
  Trash2Icon,
} from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { DocumentDetailSheet } from "@/components/documents/document-detail-sheet";
import { FileIcon } from "@/components/documents/file-icon";
import { DocumentStatusBadge } from "@/components/documents/status-badge";
import { UploadDialog } from "@/components/documents/upload-dialog";
import { AdminGuard } from "@/components/layout/admin-guard";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useDeleteDocument, useDocuments, useReindexDocument } from "@/hooks/use-documents";
import { getDocumentSize } from "@/lib/document-size-cache";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { DocumentSummary } from "@/types/document";

const PAGE_SIZE = 10;
type SortField = "filename" | "status" | "uploaded_at";

export default function DocumentsPage() {
  const documentsQuery = useDocuments();
  const deleteMutation = useDeleteDocument();
  const reindexMutation = useReindexDocument();
  const searchParams = useSearchParams();
  const router = useRouter();

  // Citation "Open" buttons in chat link here as /documents?doc={id} — deep
  // link it straight into the detail sheet instead of a plain unfiltered list.
  const [viewingId, setViewingId] = useState<string | null>(() => searchParams.get("doc"));
  const [confirmAction, setConfirmAction] = useState<{ type: "delete" | "reindex"; doc: DocumentSummary } | null>(
    null
  );
  const [uploadOpen, setUploadOpen] = useState(() => searchParams.get("upload") === "1");
  const [search, setSearch] = useState("");
  const [sortField, setSortField] = useState<SortField>("uploaded_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);

  useEffect(() => {
    setPage(1);
  }, [search]);

  function handleUploadOpenChange(next: boolean) {
    setUploadOpen(next);
    if (!next && searchParams.get("upload")) router.replace("/documents");
  }

  function toggleSort(field: SortField) {
    if (sortField === field) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortField(field);
      setSortDir("asc");
    }
  }

  async function handleConfirm() {
    if (!confirmAction) return;
    const { type, doc } = confirmAction;
    try {
      if (type === "delete") {
        await deleteMutation.mutateAsync(doc.id);
        toast.success("Document deleted", { description: doc.filename });
      } else {
        await reindexMutation.mutateAsync(doc.id);
        toast.success("Reindex started", { description: doc.filename });
      }
    } catch {
      toast.error(type === "delete" ? "Failed to delete document" : "Failed to reindex document");
    } finally {
      setConfirmAction(null);
    }
  }

  const documents = useMemo(() => documentsQuery.data ?? [], [documentsQuery.data]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return documents;
    return documents.filter((d) => d.filename.toLowerCase().includes(q));
  }, [documents, search]);

  const sorted = useMemo(() => {
    const list = [...filtered];
    list.sort((a, b) => {
      let cmp = 0;
      if (sortField === "filename") cmp = a.filename.localeCompare(b.filename);
      else if (sortField === "status") cmp = a.status.localeCompare(b.status);
      else cmp = new Date(a.uploaded_at).getTime() - new Date(b.uploaded_at).getTime();
      return sortDir === "asc" ? cmp : -cmp;
    });
    return list;
  }, [filtered, sortField, sortDir]);

  const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const pageItems = sorted.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);

  function SortHeader({ field, children }: { field: SortField; children: React.ReactNode }) {
    const active = sortField === field;
    const Icon = active ? (sortDir === "asc" ? ArrowUpIcon : ArrowDownIcon) : ArrowUpDownIcon;
    return (
      <button
        type="button"
        onClick={() => toggleSort(field)}
        className={cn(
          "flex items-center gap-1 text-left font-medium",
          active ? "text-foreground" : "text-muted-foreground hover:text-foreground"
        )}
      >
        {children}
        <Icon className="size-3" />
      </button>
    );
  }

  return (
    <AdminGuard>
      <div className="mx-auto flex max-w-5xl flex-col gap-4 p-4 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-heading text-display text-foreground">Documents</h1>
            <p className="text-sm text-muted-foreground">Manage the knowledge base&apos;s ingested documents.</p>
          </div>
          <UploadDialog open={uploadOpen} onOpenChange={handleUploadOpenChange} />
        </div>

        {documentsQuery.isError ? (
          <ErrorState error={documentsQuery.error} onRetry={() => documentsQuery.refetch()} />
        ) : (
          <>
            {!documentsQuery.isLoading && documents.length > 0 && (
              <div className="relative max-w-sm">
                <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-muted-foreground" />
                <Input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search documents by filename…"
                  className="pl-8"
                />
              </div>
            )}

            <div className="overflow-x-auto rounded-xl ring-1 ring-foreground/10">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>
                      <SortHeader field="filename">Filename</SortHeader>
                    </TableHead>
                    <TableHead>
                      <SortHeader field="status">Status</SortHeader>
                    </TableHead>
                    <TableHead>Size</TableHead>
                    <TableHead>
                      <SortHeader field="uploaded_at">Uploaded</SortHeader>
                    </TableHead>
                    <TableHead className="w-10" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {documentsQuery.isLoading &&
                    Array.from({ length: 4 }).map((_, i) => (
                      <TableRow key={i}>
                        <TableCell colSpan={5}>
                          <Skeleton className="h-6 w-full" />
                        </TableCell>
                      </TableRow>
                    ))}

                  {!documentsQuery.isLoading && documents.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={5} className="p-0">
                        <EmptyState
                          icon={FileTextIcon}
                          title="No documents yet"
                          description="Upload a PDF, Word doc, or scanned file to start building the knowledge base."
                          action={{ label: "Upload document", onClick: () => setUploadOpen(true) }}
                        />
                      </TableCell>
                    </TableRow>
                  )}

                  {!documentsQuery.isLoading && documents.length > 0 && pageItems.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={5} className="py-10 text-center text-sm text-muted-foreground">
                        No documents match &quot;{search}&quot;.
                      </TableCell>
                    </TableRow>
                  )}

                  {pageItems.map((doc) => {
                    const size = getDocumentSize(doc.id);
                    return (
                      <TableRow key={doc.id}>
                        <TableCell className="max-w-xs font-medium text-foreground">
                          <div className="flex items-center gap-2">
                            <FileIcon filename={doc.filename} className="size-3.5 shrink-0 text-muted-foreground" />
                            <span className="truncate">{doc.filename}</span>
                          </div>
                        </TableCell>
                        <TableCell>
                          <DocumentStatusBadge status={doc.status} />
                        </TableCell>
                        <TableCell className="text-muted-foreground">{size != null ? formatBytes(size) : "—"}</TableCell>
                        <TableCell className="text-muted-foreground">
                          {format(new Date(doc.uploaded_at), "PP p")}
                        </TableCell>
                        <TableCell>
                          <DropdownMenu>
                            <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label="Document actions" />}>
                              <MoreHorizontalIcon />
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end">
                              <DropdownMenuItem onClick={() => setViewingId(doc.id)}>
                                <EyeIcon />
                                View metadata
                              </DropdownMenuItem>
                              <DropdownMenuItem onClick={() => setConfirmAction({ type: "reindex", doc })}>
                                <RefreshCwIcon />
                                Reindex
                              </DropdownMenuItem>
                              <DropdownMenuItem
                                variant="destructive"
                                onClick={() => setConfirmAction({ type: "delete", doc })}
                              >
                                <Trash2Icon />
                                Delete
                              </DropdownMenuItem>
                            </DropdownMenuContent>
                          </DropdownMenu>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>

            {sorted.length > PAGE_SIZE && (
              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span>
                  Page {currentPage} of {totalPages} · {sorted.length} documents
                </span>
                <div className="flex gap-1.5">
                  <Button
                    variant="outline"
                    size="icon-sm"
                    aria-label="Previous page"
                    disabled={currentPage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    <ChevronLeftIcon />
                  </Button>
                  <Button
                    variant="outline"
                    size="icon-sm"
                    aria-label="Next page"
                    disabled={currentPage >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  >
                    <ChevronRightIcon />
                  </Button>
                </div>
              </div>
            )}
          </>
        )}

        <DocumentDetailSheet documentId={viewingId} onOpenChange={(open) => !open && setViewingId(null)} />

        <AlertDialog open={confirmAction !== null} onOpenChange={(open) => !open && setConfirmAction(null)}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>{confirmAction?.type === "delete" ? "Delete document?" : "Reindex document?"}</AlertDialogTitle>
              <AlertDialogDescription>
                {confirmAction?.type === "delete" ? (
                  <>
                    This removes <Badge variant="outline">{confirmAction?.doc.filename}</Badge> and its indexed
                    vectors permanently. This can&apos;t be undone.
                  </>
                ) : (
                  <>
                    This re-runs parsing, chunking, and embedding for{" "}
                    <Badge variant="outline">{confirmAction?.doc.filename}</Badge>. The document will be
                    temporarily unavailable in search and chat while it reprocesses.
                  </>
                )}
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Cancel</AlertDialogCancel>
              <AlertDialogAction
                variant={confirmAction?.type === "delete" ? "destructive" : "default"}
                onClick={handleConfirm}
                disabled={deleteMutation.isPending || reindexMutation.isPending}
              >
                {confirmAction?.type === "delete" ? "Delete" : "Reindex"}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>
    </AdminGuard>
  );
}
