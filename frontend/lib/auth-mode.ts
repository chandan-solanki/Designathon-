// Single source of truth for Sprint 16's login-page config, so the page,
// AuthContext, and tests all read the same resolved values instead of each
// touching process.env directly.

export type AuthMode = "mock" | "entra" | "hybrid";

const VALID_MODES: readonly AuthMode[] = ["mock", "entra", "hybrid"];

function resolveAuthMode(): AuthMode {
  const raw = process.env.NEXT_PUBLIC_AUTH_MODE;
  return (VALID_MODES as readonly string[]).includes(raw ?? "") ? (raw as AuthMode) : "hybrid";
}

export const authMode: AuthMode = resolveAuthMode();

export const msalTenantId = process.env.NEXT_PUBLIC_AZURE_TENANT_ID ?? "";
export const msalClientId = process.env.NEXT_PUBLIC_AZURE_CLIENT_ID ?? "";
export const msalRedirectUri = process.env.NEXT_PUBLIC_AZURE_REDIRECT_URI ?? "http://localhost:3000";

// Both env vars are inlined into the client bundle at build time (Next.js
// requires the NEXT_PUBLIC_ prefix for that), so ENABLE_DEV_LOGIN=false from
// the spec becomes this name — a plain, unprefixed var would just be
// undefined in the browser and silently never take effect.
export const devLoginEnabled = process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN !== "false";

// True once real app-registration values exist. Lets the login page render
// the Enterprise section (per authMode) without wiring MSAL to an empty
// clientId, which throws on initialization rather than failing gracefully.
export const isMicrosoftLoginConfigured = Boolean(msalTenantId && msalClientId);

export const showMicrosoftSection = authMode !== "mock";
export const showDeveloperSection = authMode !== "entra" && devLoginEnabled;
