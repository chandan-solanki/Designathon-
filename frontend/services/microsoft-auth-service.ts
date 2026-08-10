import { InteractionRequiredAuthError, type AccountInfo, type AuthenticationResult } from "@azure/msal-browser";

import { msalInstance, msalLoginRequest } from "@/lib/msal-config";
import type { AuthUser } from "@/types/auth";

export interface MicrosoftSession {
  // The ID token, not the (Graph-audienced) access token — see
  // lib/msal-config.ts's msalLoginRequest comment for why this is the one
  // that actually satisfies EntraIdentityProvider's audience check.
  idToken: string;
  user: AuthUser;
}

let initialized: Promise<void> | null = null;

function ensureInitialized(): Promise<void> {
  if (!initialized) initialized = msalInstance.initialize();
  return initialized;
}

// Mirrors _to_user_context() in
// backend/app/providers/azure/entra_identity_provider.py so both sides
// agree on where id/email/groups come from — MSAL has already parsed the ID
// token's claims onto the account, so no second JWT decode is needed here.
function toAuthUser(account: AccountInfo): AuthUser {
  const claims = (account.idTokenClaims ?? {}) as Record<string, unknown>;
  const groups = Array.isArray(claims.groups) ? claims.groups.map(String) : [];
  const email =
    (claims.email as string | undefined) ??
    (claims.preferred_username as string | undefined) ??
    account.username;
  return { id: account.homeAccountId, email, groups };
}

function toSession(result: AuthenticationResult): MicrosoftSession {
  if (!result.account) throw new Error("Microsoft sign-in did not return an account");
  return { idToken: result.idToken, user: toAuthUser(result.account) };
}

export async function loginWithMicrosoft(): Promise<MicrosoftSession> {
  await ensureInitialized();
  const result = await msalInstance.loginPopup(msalLoginRequest);
  msalInstance.setActiveAccount(result.account);
  return toSession(result);
}

// Called on mount so a page reload can silently re-acquire a fresh ID token
// from MSAL's own cached account instead of trusting a possibly-stale one
// out of localStorage — also doubles as the Microsoft "Token Refresh" path
// (roadmap Sprint 16 §5/§6) when called again from a scheduled timer.
// Returns null for "no cached Microsoft session", never throws for that case.
export async function restoreMicrosoftSession(): Promise<MicrosoftSession | null> {
  await ensureInitialized();
  const account = msalInstance.getActiveAccount() ?? msalInstance.getAllAccounts()[0];
  if (!account) return null;
  try {
    const result = await msalInstance.acquireTokenSilent({ ...msalLoginRequest, account });
    msalInstance.setActiveAccount(result.account ?? account);
    return toSession(result);
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError) return null;
    throw error;
  }
}

export async function logoutMicrosoft(): Promise<void> {
  await ensureInitialized();
  await msalInstance.logoutPopup({ account: msalInstance.getActiveAccount() ?? undefined });
}
