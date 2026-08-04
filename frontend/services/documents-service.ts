import type { AxiosProgressEvent } from "axios";

import { apiClient } from "@/lib/api-client";
import type { Document, DocumentSummary, ReindexResponse, UploadResponse } from "@/types/document";

export async function listDocuments(): Promise<DocumentSummary[]> {
  const { data } = await apiClient.get<DocumentSummary[]>("/documents");
  return data;
}

export async function getDocument(documentId: string): Promise<Document> {
  const { data } = await apiClient.get<Document>(`/documents/${documentId}`);
  return data;
}

export async function uploadDocument(
  file: File,
  aclTags: string[],
  onUploadProgress?: (event: AxiosProgressEvent) => void
): Promise<UploadResponse> {
  const formData = new FormData();
  formData.append("file", file);
  for (const tag of aclTags) {
    formData.append("acl_tags", tag);
  }
  const { data } = await apiClient.post<UploadResponse>("/documents/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    onUploadProgress,
  });
  return data;
}

export async function deleteDocument(documentId: string): Promise<void> {
  await apiClient.delete(`/documents/${documentId}`);
}

export async function reindexDocument(documentId: string): Promise<ReindexResponse> {
  const { data } = await apiClient.post<ReindexResponse>(`/documents/${documentId}/reindex`);
  return data;
}
