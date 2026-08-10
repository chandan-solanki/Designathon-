import { PublicClientApplication, type Configuration } from "@azure/msal-browser";

import { msalClientId, msalRedirectUri, msalTenantId } from "@/lib/auth-mode";

export const msalConfig: Configuration = {
  auth: {
    clientId: msalClientId,
    authority: `https://login.microsoftonline.com/${msalTenantId}`,
    redirectUri: msalRedirectUri,
  },
  cache: {
    cacheLocation: "localStorage",
  },
};

// "User.Read" only gets MSAL to sign the user in with no extra admin
// consent — it is never sent to our backend. The app registration has no
// exposed custom API scope (see Module 06 of the provisioning runbook), so
// the access token minted for this scope is audienced for Microsoft Graph,
// not for us. app/providers/azure/entra_identity_provider.py validates
// `audience=self._client_id` (our app's own client ID), which only the
// *ID token* carries by definition — see services/microsoft-auth-service.ts,
// which is the one place that distinction actually matters.
export const msalLoginRequest = { scopes: ["User.Read"] };

// One PublicClientApplication for the app's lifetime, per MSAL's own
// guidance against constructing it inside a component/render.
export const msalInstance = new PublicClientApplication(msalConfig);
