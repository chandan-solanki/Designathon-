import { AuthError, BrowserAuthErrorCodes } from "@azure/msal-browser";
import axios from "axios";

export type ErrorKind = "network" | "auth" | "server" | "generic";

export interface ErrorInfo {
  kind: ErrorKind;
  title: string;
  message: string;
}

// Sprint 16 §11's "Popup blocked / User cancelled / Network failure /
// Invalid token" cases, by MSAL's own error code — every @azure/msal-browser
// error (BrowserAuthError, ServerError, ClientAuthError, ...) extends this
// one base class, so a single instanceof check covers all of them.
function classifyMsalError(error: AuthError): ErrorInfo {
  switch (error.errorCode) {
    case BrowserAuthErrorCodes.userCancelled:
      return {
        kind: "auth",
        title: "Sign-in cancelled",
        message: "You closed the Microsoft sign-in window before finishing.",
      };
    case BrowserAuthErrorCodes.popupWindowError:
    case BrowserAuthErrorCodes.emptyWindowError:
      return {
        kind: "auth",
        title: "Popup blocked",
        message: "Your browser blocked the Microsoft sign-in popup. Allow popups for this site and try again.",
      };
    case BrowserAuthErrorCodes.interactionInProgressCancelled:
      return {
        kind: "auth",
        title: "Sign-in already in progress",
        message: "A Microsoft sign-in was already open. Please finish or close it, then try again.",
      };
    default:
      return {
        kind: "auth",
        title: "Microsoft sign-in failed",
        message: error.errorMessage || "Something went wrong talking to Microsoft Entra ID. Please try again.",
      };
  }
}

// Centralizes how a caught error becomes user-facing copy so every isError
// branch (documents, search, audit-log, chat, the route error boundary,
// both login flows) reads the same "what happened, is retrying worth it"
// signal instead of each page inventing its own text.
export function classifyError(error: unknown): ErrorInfo {
  if (error instanceof AuthError) {
    return classifyMsalError(error);
  }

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
