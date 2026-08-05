"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import type { AxiosProgressEvent } from "axios";
import { Loader2Icon, UploadCloudIcon } from "lucide-react";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Progress, ProgressLabel, ProgressValue } from "@/components/ui/progress";
import { useDocuments, useUploadDocument } from "@/hooks/use-documents";
import { recordDocumentSize } from "@/lib/document-size-cache";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ACL_TAG_OPTIONS } from "@/types/document";

const MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024;
const ALLOWED_EXTENSIONS = ["pdf", "doc", "docx", "png", "jpg", "jpeg", "tif", "tiff"];

const uploadSchema = z.object({
  file: z
    .instanceof(File, { message: "Select a file to upload." })
    .refine((f) => f.size <= MAX_FILE_SIZE_BYTES, `File must be smaller than ${formatBytes(MAX_FILE_SIZE_BYTES)}.`)
    .refine(
      (f) => ALLOWED_EXTENSIONS.includes(f.name.split(".").pop()?.toLowerCase() ?? ""),
      "Unsupported file type — use PDF, Word, or a scanned image."
    ),
  aclTags: z.array(z.string()).min(1, "Select at least one ACL tag."),
});

type UploadFormValues = z.infer<typeof uploadSchema>;

export function UploadDialog({
  open: openProp,
  onOpenChange: onOpenChangeProp,
}: {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
} = {}) {
  const [openState, setOpenState] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [progress, setProgress] = useState(0);
  const uploadMutation = useUploadDocument();
  const documentsQuery = useDocuments();

  const open = openProp ?? openState;
  function setOpen(next: boolean) {
    setOpenState(next);
    onOpenChangeProp?.(next);
  }

  const {
    control,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors },
  } = useForm<UploadFormValues>({
    resolver: zodResolver(uploadSchema),
    defaultValues: { aclTags: [] },
  });

  const file = watch("file");

  function toggleTag(tag: string, current: string[]) {
    setValue(
      "aclTags",
      current.includes(tag) ? current.filter((t) => t !== tag) : [...current, tag],
      { shouldValidate: true }
    );
  }

  async function onSubmit(values: UploadFormValues) {
    setProgress(0);
    // Filename-only heuristic (no content hash from the backend) — a
    // same-name upload is a common accident (re-uploading instead of
    // reindexing), so this warns but doesn't block; the upload proceeds.
    const isDuplicateName = (documentsQuery.data ?? []).some(
      (doc) => doc.filename.trim().toLowerCase() === values.file.name.trim().toLowerCase()
    );
    if (isDuplicateName) {
      toast.warning("A document with this filename already exists", {
        description: "Uploading anyway — this will create a second, separate document.",
      });
    }
    try {
      const response = await uploadMutation.mutateAsync({
        file: values.file,
        aclTags: values.aclTags,
        onUploadProgress: (event: AxiosProgressEvent) => {
          if (event.total) setProgress(Math.round((event.loaded / event.total) * 100));
        },
      });
      recordDocumentSize(response.document_id, values.file.size);
      toast.success("Document uploaded", {
        description: `${values.file.name} was ingested and indexed.`,
      });
      reset({ aclTags: [], file: undefined });
      setOpen(false);
    } catch (error) {
      const message =
        (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Upload failed. Check the file and try again.";
      toast.error("Upload failed", { description: message });
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) reset({ aclTags: [], file: undefined });
      }}
    >
      <DialogTrigger render={<Button><UploadCloudIcon />Upload</Button>} />
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Upload document</DialogTitle>
          <DialogDescription>
            At least one ACL tag is required — untagged documents can&apos;t be indexed, since access control is
            enforced at query time from these tags.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4">
          <Controller
            control={control}
            name="file"
            render={({ field }) => (
              <div
                className={cn(
                  "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed border-input px-4 py-8 text-center transition-colors",
                  isDragging && "border-primary bg-primary/5 scale-[1.01]"
                )}
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                  const dropped = e.dataTransfer.files?.[0];
                  if (dropped) field.onChange(dropped);
                }}
                onClick={() => document.getElementById("upload-file-input")?.click()}
              >
                <UploadCloudIcon className={cn("size-6 text-muted-foreground transition-transform", isDragging && "scale-110 text-primary")} />
                <p className="text-sm text-foreground">
                  {file ? `${file.name} (${formatBytes(file.size)})` : "Drag & drop a file, or click to browse"}
                </p>
                <p className="text-xs text-muted-foreground">
                  PDF, Word, or scanned documents · up to {formatBytes(MAX_FILE_SIZE_BYTES)}
                </p>
                <input
                  id="upload-file-input"
                  type="file"
                  className="hidden"
                  onChange={(e) => field.onChange(e.target.files?.[0])}
                />
              </div>
            )}
          />
          {errors.file && <p className="text-xs text-destructive">{errors.file.message}</p>}

          <div className="flex flex-col gap-2">
            <Label>ACL tags</Label>
            <Controller
              control={control}
              name="aclTags"
              render={({ field }) => (
                <div className="flex flex-wrap gap-2">
                  {ACL_TAG_OPTIONS.map((tag) => {
                    const selected = field.value.includes(tag);
                    return (
                      <button
                        type="button"
                        key={tag}
                        onClick={() => toggleTag(tag, field.value)}
                        className={cn(
                          "cursor-pointer rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                          selected
                            ? "border-primary bg-primary text-primary-foreground"
                            : "border-input bg-transparent text-muted-foreground hover:bg-muted"
                        )}
                      >
                        {tag}
                      </button>
                    );
                  })}
                </div>
              )}
            />
            {errors.aclTags && <p className="text-xs text-destructive">{errors.aclTags.message}</p>}
          </div>

          {uploadMutation.isPending && (
            <Progress value={progress}>
              <ProgressLabel>Uploading…</ProgressLabel>
              <ProgressValue />
            </Progress>
          )}

          <DialogFooter>
            <Button type="submit" disabled={uploadMutation.isPending} className="w-full sm:w-auto">
              {uploadMutation.isPending ? (
                <>
                  <Loader2Icon className="animate-spin" />
                  {progress < 100 ? "Uploading…" : "Indexing…"}
                </>
              ) : (
                "Upload"
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
