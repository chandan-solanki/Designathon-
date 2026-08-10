import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserAuthError, BrowserAuthErrorCodes } from "@azure/msal-browser";
import { ThemeProvider } from "next-themes";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";

// lib/auth-mode.ts resolves NEXT_PUBLIC_AZURE_TENANT_ID/CLIENT_ID once at
// module load, so the "Microsoft configured" scenario needs the env stubbed
// *before* app/login/page.tsx (and everything it transitively imports) is
// first evaluated — hence vi.resetModules() + a fresh dynamic import here,
// rather than the static top-of-file import login-page.test.tsx uses for
// the (unconfigured) default case.
const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/services/auth-service", () => ({
  devLogin: vi.fn(),
}));

const loginWithMicrosoft = vi.fn();
vi.mock("@/services/microsoft-auth-service", () => ({
  loginWithMicrosoft: () => loginWithMicrosoft(),
  restoreMicrosoftSession: vi.fn().mockResolvedValue(null),
  logoutMicrosoft: vi.fn(),
}));

let LoginPage: (typeof import("@/app/login/page"))["default"];
let AuthProvider: (typeof import("@/hooks/use-auth"))["AuthProvider"];

beforeAll(async () => {
  vi.stubEnv("NEXT_PUBLIC_AZURE_TENANT_ID", "test-tenant-id");
  vi.stubEnv("NEXT_PUBLIC_AZURE_CLIENT_ID", "test-client-id");
  vi.resetModules();
  ({ default: LoginPage } = await import("@/app/login/page"));
  ({ AuthProvider } = await import("@/hooks/use-auth"));
});

function renderLogin() {
  return render(
    <ThemeProvider attribute="class">
      <AuthProvider>
        <LoginPage />
        <Toaster />
      </AuthProvider>
    </ThemeProvider>
  );
}

beforeEach(() => {
  window.localStorage.clear();
  loginWithMicrosoft.mockReset();
  replace.mockReset();
});

describe("LoginPage (NEXT_PUBLIC_AZURE_TENANT_ID/CLIENT_ID configured)", () => {
  it("enables the Microsoft button", () => {
    renderLogin();
    expect(screen.getByRole("button", { name: /Sign in with Microsoft/ })).toBeEnabled();
  });

  it("logs in via Microsoft, storing the ID token under the same keys dev login uses", async () => {
    loginWithMicrosoft.mockResolvedValue({
      idToken: "ms.id.token",
      user: { id: "oid-123", email: "person@tenant.onmicrosoft.com", groups: ["AllEmployees"] },
    });
    const user = userEvent.setup();
    renderLogin();

    await user.click(screen.getByRole("button", { name: /Sign in with Microsoft/ }));

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/dashboard"));
    expect(window.localStorage.getItem("rag.access_token")).toBe("ms.id.token");
    expect(window.localStorage.getItem("rag.auth_method")).toBe("microsoft");
  });

  it("shows a friendly message when the sign-in popup is blocked", async () => {
    loginWithMicrosoft.mockRejectedValue(
      new BrowserAuthError(BrowserAuthErrorCodes.popupWindowError, "test-correlation-id")
    );
    const user = userEvent.setup();
    renderLogin();

    await user.click(screen.getByRole("button", { name: /Sign in with Microsoft/ }));

    await screen.findByText(/browser blocked the Microsoft sign-in popup/);
    expect(replace).not.toHaveBeenCalled();
  });

  it("shows a friendly message when the user cancels", async () => {
    loginWithMicrosoft.mockRejectedValue(
      new BrowserAuthError(BrowserAuthErrorCodes.userCancelled, "test-correlation-id")
    );
    const user = userEvent.setup();
    renderLogin();

    await user.click(screen.getByRole("button", { name: /Sign in with Microsoft/ }));

    await screen.findByText(/closed the Microsoft sign-in window/);
  });
});
