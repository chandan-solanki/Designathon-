import { AxiosError } from "axios";
import { BrowserAuthError, BrowserAuthErrorCodes, ServerError } from "@azure/msal-browser";
import { describe, expect, it } from "vitest";

import { classifyError } from "@/lib/error-utils";

function axiosErrorWithResponse(status: number, detail?: string): AxiosError {
  const error = new AxiosError("Request failed");
  error.response = {
    status,
    data: detail ? { detail } : {},
    statusText: "",
    headers: {},
    // @ts-expect-error -- test double, config shape is irrelevant here
    config: {},
  };
  return error;
}

describe("classifyError", () => {
  it("classifies a response-less axios error as a network failure", () => {
    const info = classifyError(new AxiosError("Network Error"));
    expect(info.kind).toBe("network");
  });

  it("classifies 401/403 as auth, preferring the backend's own detail", () => {
    expect(classifyError(axiosErrorWithResponse(401, "Session expired")).message).toBe("Session expired");
    expect(classifyError(axiosErrorWithResponse(403)).kind).toBe("auth");
  });

  it("classifies 5xx as a server error", () => {
    expect(classifyError(axiosErrorWithResponse(503)).kind).toBe("server");
  });

  it("falls back to a generic kind for other statuses, still surfacing backend detail", () => {
    const info = classifyError(axiosErrorWithResponse(404, "Unknown user"));
    expect(info.kind).toBe("generic");
    expect(info.message).toBe("Unknown user");
  });

  it("classifies a popup-blocked MSAL error", () => {
    const info = classifyError(new BrowserAuthError(BrowserAuthErrorCodes.popupWindowError, "test-correlation-id"));
    expect(info.title).toBe("Popup blocked");
  });

  it("classifies a user-cancelled MSAL error", () => {
    const info = classifyError(new BrowserAuthError(BrowserAuthErrorCodes.userCancelled, "test-correlation-id"));
    expect(info.title).toBe("Sign-in cancelled");
  });

  it("falls back to a generic Microsoft sign-in message for other MSAL errors", () => {
    const info = classifyError(
      new ServerError("invalid_token", "test-correlation-id", "token validation failed")
    );
    expect(info.title).toBe("Microsoft sign-in failed");
    expect(info.message).toContain("token validation failed");
  });

  it("classifies a non-axios, non-MSAL error using its own message", () => {
    const info = classifyError(new Error("something exploded"));
    expect(info.kind).toBe("generic");
    expect(info.message).toBe("something exploded");
  });
});
