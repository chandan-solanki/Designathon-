"use client";

import { format } from "date-fns";
import { EyeIcon, MoreHorizontalIcon, RefreshCwIcon, Trash2Icon } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { DocumentDetailSheet } from "@/components/documents/document-detail-sheet";
import { DocumentStatusBadge } from "@/components/documents/status-badge";
import { UploadDialog } from "@/components/documents/upload-dialog";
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
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useDeleteDocument, useDocuments, useReindexDocument } from "@/hooks/use-documents";
import type { DocumentSummary } from "@/types/document";

export default function DocumentsPage() {
  const documentsQuery = useDocuments();
  const deleteMutation = useDeleteDocument();
  const reindexMutation = useReindexDocument();
  const searchParams = useSearchParams();

  // Citation "Open" buttons in chat link here as /documents?doc={id} — deep
  // link it straight into the detail sheet instead of a plain unfiltered list.
  const [viewingId, setViewingId] = useState<string | null>(() => searchParams.get("doc"));
  const [deleteTarget, setDeleteTarget] = useState<DocumentSummary | null>(null);

  async function handleDelete() {
    if (!deleteTarget) return;
    try {
      await deleteMutation.mutateAsync(deleteTarget.id);
      toast.success("Document deleted", { description: deleteTarget.filename });
    } catch {
      toast.error("Failed to delete document");
    } finally {
      setDeleteTarget(null);
    }
  }

  async function handleReindex(doc: DocumentSummary) {
    try {
      await reindexMutation.mutateAsync(doc.id);
      toast.success("Reindex started", { description: doc.filename });
    } catch {
      toast.error("Failed to reindex document");
    }
  }

  const documents = documentsQuery.data ?? [];

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-4 p-4 sm:p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-heading text-xl font-semibold text-foreground">Documents</h1>
          <p className="text-sm text-muted-foreground">Manage the knowledge base&apos;s ingested documents.</p>
        </div>
        <UploadDialog />
      </div>

      <div className="overflow-hidden rounded-xl ring-1 ring-foreground/10">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Filename</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Uploaded</TableHead>
              <TableHead className="w-10" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {documentsQuery.isLoading &&
              Array.from({ length: 4 }).map((_, i) => (
                <TableRow key={i}>
                  <TableCell colSpan={4}>
                    <Skeleton className="h-6 w-full" />
                  </TableCell>
                </TableRow>
              ))}

            {!documentsQuery.isLoading && documents.length === 0 && (
              <TableRow>
                <TableCell colSpan={4} className="py-10 text-center text-sm text-muted-foreground">
                  No documents uploaded yet. Click Upload to add the first one.
                </TableCell>
              </TableRow>
            )}

            {documents.map((doc) => (
              <TableRow key={doc.id}>
                <TableCell className="max-w-xs truncate font-medium text-foreground">{doc.filename}</TableCell>
                <TableCell>
                  <DocumentStatusBadge status={doc.status} />
                </TableCell>
                <TableCell className="text-muted-foreground">
                  {format(new Date(doc.uploaded_at), "PP p")}
                </TableCell>
                <TableCell>
                  <DropdownMenu>
                    <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" />}>
                      <MoreHorizontalIcon />
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem onClick={() => setViewingId(doc.id)}>
                        <EyeIcon />
                        View metadata
                      </DropdownMenuItem>
                      <DropdownMenuItem onClick={() => handleReindex(doc)}>
                        <RefreshCwIcon />
                        Reindex
                      </DropdownMenuItem>
                      <DropdownMenuItem variant="destructive" onClick={() => setDeleteTarget(doc)}>
                        <Trash2Icon />
                        Delete
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <DocumentDetailSheet documentId={viewingId} onOpenChange={(open) => !open && setViewingId(null)} />

      <AlertDialog open={deleteTarget !== null} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete document?</AlertDialogTitle>
            <AlertDialogDescription>
              This removes <Badge variant="outline">{deleteTarget?.filename}</Badge> and its indexed vectors
              permanently. This can&apos;t be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={handleDelete}
              disabled={deleteMutation.isPending}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
