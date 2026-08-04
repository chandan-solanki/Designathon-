export type DocumentStatus =
  | "uploaded"
  | "parsing"
  | "chunking"
  | "embedding"
  | "indexed"
  | "failed";

export interface DocumentSummary {
  id: string;
  filename: string;
  status: DocumentStatus;
  uploaded_at: string;
}

export interface Document {
  id: string;
  filename: string;
  content_type: string;
  storage_uri: string;
  acl_tags: string[];
  status: DocumentStatus;
  uploaded_by: string;
  uploaded_at: string;
  updated_at: string;
  error_message: string | null;
}

export interface UploadResponse {
  document_id: string;
  filename: string;
  status: DocumentStatus;
}

export interface ReindexResponse {
  document_id: string;
  filename: string;
  status: DocumentStatus;
}

// Known ACL tag catalog for the upload dialog. The backend accepts any
// non-empty string tags (see POST /documents/upload), but these mirror the
// group names MockIdentityProvider actually grants so uploaded docs are
// retrievable by at least one seeded demo persona.
export const ACL_TAG_OPTIONS = ["Admin", "Finance", "HR", "AllEmployees"] as const;

export const DOCUMENT_STATUS_SEQUENCE: DocumentStatus[] = [
  "uploaded",
  "parsing",
  "chunking",
  "embedding",
  "indexed",
];
