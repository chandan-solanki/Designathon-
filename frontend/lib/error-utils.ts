import axios from "axios";

export type ErrorKind = "network" | "auth" | "server" | "generic";

export interface ErrorInfo {
  kind: ErrorKind;
  title: string;
  message: string;
}

// Centralizes how a caught error becomes user-facing copy so every isError
// branch (documents, search, audit-log, chat, the route error boundary)
// reads the same "what happened, is retrying worth it" signal instead of
// each page inventing its own text.
export function classifyError(error: unknown): ErrorInfo {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return {
        kind: "network",
        title: "Can't reach the server",
        message: "The backend didn't respond. Check your connection and that the server is running.",
      };
    }
    const status = error.response.status;
    const detail = (error.response.data as { detail?: string } | undefined)?.detail;
    if (status === 401 || status === 403) {
      return {
        kind: "auth",
        title: "Access denied",
        message: detail ?? "Your session may have expired, or you don't have access to this.",
      };
    }
    if (status >= 500) {
      return {
        kind: "server",
        title: "Server error",
        message: detail ?? "Something went wrong on the server. Please try again.",
      };
    }
    return {
      kind: "generic",
      title: "Request failed",
      message: detail ?? "That request couldn't be completed.",
    };
  }

  return {
    kind: "generic",
    title: "Something went wrong",
    message: error instanceof Error ? error.message : "An unexpected error occurred.",
  };
}
