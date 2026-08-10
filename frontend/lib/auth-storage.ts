import type { AuthUser } from "@/types/auth";

const TOKEN_KEY = "rag.access_token";
const USER_KEY = "rag.user";
const METHOD_KEY = "rag.auth_method";

// Which flow produced the stored token — read on logout (to also end the
// Microsoft SSO session or not) and on session restore (to decide whether
// to silently re-acquire via MSAL rather than trust a cached token as-is).
export type AuthMethod = "dev" | "microsoft";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function getStoredUser(): AuthUser | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export function getStoredAuthMethod(): AuthMethod | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(METHOD_KEY);
  return raw === "dev" || raw === "microsoft" ? raw : null;
}

// Same storage slot for both auth methods — the dev JWT and the Microsoft ID
// token are stored and sent to the backend identically (see api-client.ts's
// interceptor, which is unaware auth method exists at all).
export function setStoredSession(token: string, user: AuthUser, method: AuthMethod): void {
  window.localStorage.setItem(TOKEN_KEY, token);
  window.localStorage.setItem(USER_KEY, JSON.stringify(user));
  window.localStorage.setItem(METHOD_KEY, method);
}

export function clearStoredSession(): void {
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(USER_KEY);
  window.localStorage.removeItem(METHOD_KEY);
}
