"use client";

import type { AxiosProgressEvent } from "axios";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  deleteDocument,
  getDocument,
  listDocuments,
  reindexDocument,
  uploadDocument,
} from "@/services/documents-service";
import { DOCUMENT_STATUS_SEQUENCE } from "@/types/document";
import type { DocumentSummary } from "@/types/document";

const DOCUMENTS_KEY = ["documents"] as const;
const POLL_INTERVAL_MS = 3000;

// "indexed"/"failed" are terminal — everything earlier in the sequence is
// still being worked on by the ingestion pipeline and worth polling for.
const NON_TERMINAL_STATUSES = new Set(DOCUMENT_STATUS_SEQUENCE.slice(0, -1));

export function useDocuments(options: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: DOCUMENTS_KEY,
    queryFn: listDocuments,
    enabled: options.enabled ?? true,
    refetchInterval: (query) => {
      const docs = (query.state.data as DocumentSummary[] | undefined) ?? [];
      return docs.some((d) => NON_TERMINAL_STATUSES.has(d.status)) ? POLL_INTERVAL_MS : false;
    },
  });
}

export function useDocument(documentId: string | undefined) {
  return useQuery({
    queryKey: ["documents", documentId],
    queryFn: () => getDocument(documentId as string),
    enabled: Boolean(documentId),
  });
}

export function useUploadDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      file,
      aclTags,
      onUploadProgress,
    }: {
      file: File;
      aclTags: string[];
      onUploadProgress?: (event: AxiosProgressEvent) => void;
    }) => uploadDocument(file, aclTags, onUploadProgress),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: DOCUMENTS_KEY });
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => deleteDocument(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: DOCUMENTS_KEY });
    },
  });
}

export function useReindexDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => reindexDocument(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: DOCUMENTS_KEY });
    },
  });
}
