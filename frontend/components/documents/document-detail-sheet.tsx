"use client";

import { format } from "date-fns";
import { CircleAlertIcon } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { DocumentStatusBadge } from "@/components/documents/status-badge";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocument } from "@/hooks/use-documents";

function Field({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs text-muted-foreground">{label}</span>
      <div className="text-sm text-foreground">{value}</div>
    </div>
  );
}

export function DocumentDetailSheet({
  documentId,
  onOpenChange,
}: {
  documentId: string | null;
  onOpenChange: (open: boolean) => void;
}) {
  const { data: document, isLoading } = useDocument(documentId ?? undefined);

  return (
    <Sheet open={documentId !== null} onOpenChange={onOpenChange}>
      <SheetContent>
        <SheetHeader>
          <SheetTitle>Document details</SheetTitle>
          <SheetDescription>Metadata as stored by the ingestion pipeline.</SheetDescription>
        </SheetHeader>

        <div className="flex flex-col gap-4 overflow-y-auto px-4 pb-4">
          {isLoading && (
            <>
              <Skeleton className="h-5 w-3/4" />
              <Skeleton className="h-5 w-1/2" />
              <Skeleton className="h-5 w-2/3" />
            </>
          )}

          {document && (
            <>
              <Field label="Filename" value={document.filename} />
              <Field label="Status" value={<DocumentStatusBadge status={document.status} />} />
              <Field label="Content type" value={document.content_type} />
              <Field
                label="ACL tags"
                value={
                  <div className="flex flex-wrap gap-1.5">
                    {document.acl_tags.map((tag) => (
                      <Badge key={tag} variant="outline">
                        {tag}
                      </Badge>
                    ))}
                  </div>
                }
              />
              <Field label="Uploaded by" value={document.uploaded_by} />
              <Field label="Uploaded at" value={format(new Date(document.uploaded_at), "PPpp")} />
              <Field label="Last updated" value={format(new Date(document.updated_at), "PPpp")} />
              <Field label="Document ID" value={<code className="text-xs">{document.id}</code>} />
              {document.error_message && (
                <div className="flex items-start gap-2 rounded-lg bg-destructive/10 p-3 text-sm text-destructive">
                  <CircleAlertIcon className="mt-0.5 size-4 shrink-0" />
                  <span>{document.error_message}</span>
                </div>
              )}
            </>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
