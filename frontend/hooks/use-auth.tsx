"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import {
  type AuthMethod,
  clearStoredSession,
  getStoredAuthMethod,
  getStoredToken,
  getStoredUser,
  setStoredSession,
} from "@/lib/auth-storage";
import { isMicrosoftLoginConfigured } from "@/lib/auth-mode";
import { classifyError } from "@/lib/error-utils";
import { getJwtExpiryMs } from "@/lib/jwt";
import {
  loginWithMicrosoft,
  logoutMicrosoft,
  restoreMicrosoftSession,
} from "@/services/microsoft-auth-service";
import { devLogin } from "@/services/auth-service";
import type { AuthUser } from "@/types/auth";

interface AuthContextValue {
  user: AuthUser | null;
  authMethod: AuthMethod | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  loginDev: (email: string) => Promise<AuthUser>;
  loginMicrosoft: () => Promise<AuthUser>;
  logout: () => Promise<void>;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

// How long before a Microsoft ID token's own expiry to proactively refresh
// it (Entra tokens are typically valid ~60-90 min, far shorter than the
// dev-login JWT's 8 hours — see backend/app/providers/local/mock_identity_provider.py
// — which has no refresh endpoint at all and relies on auto-logout instead).
const MICROSOFT_REFRESH_SKEW_MS = 5 * 60 * 1000;

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authMethod, setAuthMethod] = useState<AuthMethod | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const expiryTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Breaks the applySession <-> refreshMicrosoft circular reference below
  // without pulling refreshMicrosoft into applySession's own dependency
  // array (which would re-arm the timer on every render).
  const refreshMicrosoftRef = useRef<() => void>(() => {});

  const clearSession = useCallback(() => {
    if (expiryTimer.current) clearTimeout(expiryTimer.current);
    clearStoredSession();
    setUser(null);
    setAuthMethod(null);
  }, []);

  const applySession = useCallback(
    (token: string, sessionUser: AuthUser, method: AuthMethod) => {
      setStoredSession(token, sessionUser, method);
      setUser(sessionUser);
      setAuthMethod(method);
      setError(null);

      if (expiryTimer.current) clearTimeout(expiryTimer.current);
      const expiryMs = getJwtExpiryMs(token);
      if (expiryMs === null) return;
      const msUntilExpiry = expiryMs - Date.now();

      if (method === "microsoft") {
        const delay = Math.max(msUntilExpiry - MICROSOFT_REFRESH_SKEW_MS, 0);
        expiryTimer.current = setTimeout(() => refreshMicrosoftRef.current(), delay);
      } else {
        // No refresh path for dev-login — see MICROSOFT_REFRESH_SKEW_MS comment.
        expiryTimer.current = setTimeout(() => clearSession(), Math.max(msUntilExpiry, 0));
      }
    },
    [clearSession]
  );

  const refreshMicrosoft = useCallback(async () => {
    try {
      const session = await restoreMicrosoftSession();
      if (session) {
        applySession(session.idToken, session.user, "microsoft");
      } else {
        clearSession();
      }
    } catch {
      clearSession();
    }
  }, [applySession, clearSession]);

  useEffect(() => {
    refreshMicrosoftRef.current = () => void refreshMicrosoft();
  }, [refreshMicrosoft]);

  // Runs once on mount (never during SSR) to restore whichever session was
  // active before a reload. Microsoft sessions are never trusted as-is out
  // of localStorage — always re-acquired fresh from MSAL's own silent
  // cache, which is also how Sprint 16 §6's "Token Refresh (Microsoft)"
  // requirement is satisfied on every load, not just long-lived tabs.
  useEffect(() => {
    async function restore() {
      const method = getStoredAuthMethod();

      if (method === "microsoft") {
        try {
          const session = await restoreMicrosoftSession();
          if (session) {
            applySession(session.idToken, session.user, "microsoft");
          } else {
            clearSession();
          }
        } catch {
          clearSession();
        }
      } else if (method === "dev") {
        const token = getStoredToken();
        const storedUser = getStoredUser();
        const expiryMs = token ? getJwtExpiryMs(token) : null;
        if (token && storedUser && expiryMs !== null && expiryMs > Date.now()) {
          applySession(token, storedUser, "dev");
        } else {
          clearSession();
        }
      }
      setIsLoading(false);
    }
    void restore();
    // Intentionally mount-only: applySession/clearSession are stable
    // (useCallback, empty/stable deps), and re-running this on every render
    // would re-restore an already-established session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loginDev = useCallback(
    async (email: string) => {
      setError(null);
      try {
        const response = await devLogin(email);
        const authUser: AuthUser = {
          id: response.user.id,
          email: response.user.id,
          groups: response.user.groups,
        };
        applySession(response.access_token, authUser, "dev");
        return authUser;
      } catch (err) {
        setError(classifyError(err).message);
        throw err;
      }
    },
    [applySession]
  );

  const loginMicrosoft = useCallback(async () => {
    setError(null);
    try {
      const session = await loginWithMicrosoft();
      applySession(session.idToken, session.user, "microsoft");
      return session.user;
    } catch (err) {
      setError(classifyError(err).message);
      throw err;
    }
  }, [applySession]);

  const logout = useCallback(async () => {
    const method = getStoredAuthMethod();
    clearSession();
    if (method === "microsoft" && isMicrosoftLoginConfigured) {
      try {
        await logoutMicrosoft();
      } catch {
        // Local state is already cleared — losing the round trip that also
        // ends the Microsoft SSO session isn't fatal (see spec §7); the
        // user still lands back on /login either way, just possibly still
        // SSO'd with Microsoft for a subsequent sign-in attempt.
      }
    }
    if (typeof window !== "undefined") {
      window.location.href = "/login";
    }
  }, [clearSession]);

  const clearError = useCallback(() => setError(null), []);

  return (
    <AuthContext.Provider
      value={{
        user,
        authMethod,
        isAuthenticated: Boolean(user),
        isLoading,
        error,
        loginDev,
        loginMicrosoft,
        logout,
        clearError,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
