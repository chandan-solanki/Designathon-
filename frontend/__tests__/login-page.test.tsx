import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ThemeProvider } from "next-themes";
import { beforeEach, describe, expect, it, vi } from "vitest";

import LoginPage from "@/app/login/page";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider } from "@/hooks/use-auth";

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

const devLogin = vi.fn();
vi.mock("@/services/auth-service", () => ({
  devLogin: (email: string) => devLogin(email),
}));

const loginWithMicrosoft = vi.fn();
const restoreMicrosoftSession = vi.fn();
const logoutMicrosoft = vi.fn();
vi.mock("@/services/microsoft-auth-service", () => ({
  loginWithMicrosoft: () => loginWithMicrosoft(),
  restoreMicrosoftSession: () => restoreMicrosoftSession(),
  logoutMicrosoft: () => logoutMicrosoft(),
}));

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
  devLogin.mockReset();
  loginWithMicrosoft.mockReset();
  restoreMicrosoftSession.mockReset().mockResolvedValue(null);
  logoutMicrosoft.mockReset();
  replace.mockReset();
});

// This file covers the test environment's default resolved config — hybrid
// mode, Developer Login enabled, Microsoft unconfigured (no
// NEXT_PUBLIC_AZURE_TENANT_ID/CLIENT_ID set) — since lib/auth-mode.ts reads
// process.env once at module load. Scenarios needing a *different* resolved
// config (Microsoft configured, dev login disabled) live in
// login-page-config-variants.test.tsx, which stubs env vars and re-imports
// fresh via vi.resetModules() before rendering.
describe("LoginPage (default config: hybrid, dev login enabled, Microsoft unconfigured)", () => {
  it("shows both sections, separated by OR", () => {
    renderLogin();
    expect(screen.getByRole("heading", { name: "Enterprise Login" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Developer Login" })).toBeInTheDocument();
    expect(screen.getByText("OR")).toBeInTheDocument();
  });

  it("disables the Microsoft button and explains why", () => {
    renderLogin();
    expect(screen.getByRole("button", { name: /Sign in with Microsoft/ })).toBeDisabled();
    expect(screen.getByText(/Microsoft sign-in isn.t configured yet/)).toBeInTheDocument();
    expect(loginWithMicrosoft).not.toHaveBeenCalled();
  });

  it("logs in as the selected demo user and redirects to /dashboard", async () => {
    devLogin.mockResolvedValue({
      access_token: "dev.jwt.token",
      token_type: "bearer",
      user: { id: "admin@example.com", groups: ["Admin", "AllEmployees"] },
    });
    const user = userEvent.setup();
    renderLogin();

    await user.click(screen.getByRole("combobox", { name: "Select a user" }));
    await user.click(screen.getByRole("option", { name: /Admin User/ }));
    await user.click(screen.getByRole("button", { name: "Continue" }));

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/dashboard"));
    expect(devLogin).toHaveBeenCalledWith("admin@example.com");
    expect(window.localStorage.getItem("rag.access_token")).toBe("dev.jwt.token");
    expect(window.localStorage.getItem("rag.auth_method")).toBe("dev");
  });

  it("shows the backend's own error detail when dev login fails", async () => {
    devLogin.mockRejectedValue({
      isAxiosError: true,
      response: { status: 404, data: { detail: "Unknown user" } },
    });
    const user = userEvent.setup();
    renderLogin();

    await user.click(screen.getByRole("combobox", { name: "Select a user" }));
    await user.click(screen.getByRole("option", { name: /HR User/ }));
    await user.click(screen.getByRole("button", { name: "Continue" }));

    await screen.findByText("Unknown user");
    expect(replace).not.toHaveBeenCalled();
  });

  it("disables Continue until a user is selected", () => {
    renderLogin();
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();
  });
});
