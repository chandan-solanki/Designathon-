import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider, useAuth } from "@/hooks/use-auth";

vi.mock("@/services/auth-service", () => ({ devLogin: vi.fn() }));
vi.mock("@/services/microsoft-auth-service", () => ({
  loginWithMicrosoft: vi.fn(),
  restoreMicrosoftSession: vi.fn().mockResolvedValue(null),
  logoutMicrosoft: vi.fn(),
}));

function Probe() {
  const { user, isAuthenticated, isLoading, logout } = useAuth();
  if (isLoading) return <div>loading</div>;
  return (
    <div>
      <span>{isAuthenticated ? `signed in as ${user?.email}` : "signed out"}</span>
      <button onClick={() => void logout()}>sign out</button>
    </div>
  );
}

function renderProbe() {
  return render(
    <AuthProvider>
      <Probe />
    </AuthProvider>
  );
}

// alg "none", unsigned — fine here since only the exp claim is ever read
// client-side (see lib/jwt.ts's own docstring on why that's safe).
function jwtExpiringInSeconds(seconds: number): string {
  const header = btoa(JSON.stringify({ alg: "none" }));
  const payload = btoa(JSON.stringify({ exp: Date.now() / 1000 + seconds }));
  return `${header}.${payload}.`;
}

function seedDevSession(token: string) {
  window.localStorage.setItem("rag.access_token", token);
  window.localStorage.setItem("rag.user", JSON.stringify({ id: "a", email: "a@example.com", groups: [] }));
  window.localStorage.setItem("rag.auth_method", "dev");
}

beforeEach(() => {
  window.localStorage.clear();
});

describe("AuthProvider — session restore", () => {
  it("restores a still-valid dev session from localStorage on mount", async () => {
    seedDevSession(jwtExpiringInSeconds(3600));
    renderProbe();
    await screen.findByText("signed in as a@example.com");
  });

  it("clears an already-expired dev session instead of restoring it", async () => {
    seedDevSession(jwtExpiringInSeconds(-10));
    renderProbe();
    await screen.findByText("signed out");
    expect(window.localStorage.getItem("rag.access_token")).toBeNull();
  });

  it("starts signed out when localStorage is empty", async () => {
    renderProbe();
    await screen.findByText("signed out");
  });
});

describe("AuthProvider — auto logout on expiration", () => {
  it("logs out on its own shortly after the restored token's exp passes, tab left open", async () => {
    seedDevSession(jwtExpiringInSeconds(0.1));
    renderProbe();

    await screen.findByText("signed in as a@example.com");
    await waitFor(() => expect(screen.getByText("signed out")).toBeInTheDocument(), { timeout: 2000 });
    expect(window.localStorage.getItem("rag.access_token")).toBeNull();
  });
});

describe("AuthProvider — logout", () => {
  it("clears all three storage keys, not just the token", async () => {
    seedDevSession(jwtExpiringInSeconds(3600));
    renderProbe();
    await screen.findByText("signed in as a@example.com");

    screen.getByRole("button", { name: "sign out" }).click();

    await screen.findByText("signed out");
    expect(window.localStorage.getItem("rag.access_token")).toBeNull();
    expect(window.localStorage.getItem("rag.user")).toBeNull();
    expect(window.localStorage.getItem("rag.auth_method")).toBeNull();
  });
});
