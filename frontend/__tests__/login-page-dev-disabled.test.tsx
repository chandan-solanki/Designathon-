import { render, screen } from "@testing-library/react";
import { ThemeProvider } from "next-themes";
import { beforeAll, describe, expect, it, vi } from "vitest";

// See login-page-microsoft-configured.test.tsx for why this needs
// vi.resetModules() + a fresh dynamic import rather than a static one.
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
}));
vi.mock("@/services/auth-service", () => ({ devLogin: vi.fn() }));
vi.mock("@/services/microsoft-auth-service", () => ({
  loginWithMicrosoft: vi.fn(),
  restoreMicrosoftSession: vi.fn().mockResolvedValue(null),
  logoutMicrosoft: vi.fn(),
}));

let LoginPage: (typeof import("@/app/login/page"))["default"];
let AuthProvider: (typeof import("@/hooks/use-auth"))["AuthProvider"];

beforeAll(async () => {
  vi.stubEnv("NEXT_PUBLIC_ENABLE_DEV_LOGIN", "false");
  vi.resetModules();
  ({ default: LoginPage } = await import("@/app/login/page"));
  ({ AuthProvider } = await import("@/hooks/use-auth"));
});

describe("LoginPage (NEXT_PUBLIC_ENABLE_DEV_LOGIN=false)", () => {
  it("hides Developer Login even though the default mode is hybrid", () => {
    render(
      <ThemeProvider attribute="class">
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </ThemeProvider>
    );

    expect(screen.getByRole("heading", { name: "Enterprise Login" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Developer Login" })).not.toBeInTheDocument();
    expect(screen.queryByText("OR")).not.toBeInTheDocument();
  });
});
