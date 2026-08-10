# Authentication

Two sign-in methods behind one interface: Microsoft Entra ID for production, Developer Login for
environments where test users cannot be created.

![Authentication sequence](diagrams/authentication-sequence.png)
*Source: [`diagrams/authentication-sequence.drawio`](diagrams/authentication-sequence.drawio)*

---

## 1. Why both exist

Entra ID is the production path and is fully implemented on both sides. Developer Login exists
because this project was built against a **shared training tenant that does not permit creating
internal users or assigning custom security groups** — which makes it impossible to demonstrate
security trimming with real accounts, since demonstrating it requires several users in different
groups.

Developer Login is therefore not technical debt or a shortcut; it is a response to an environmental
constraint, and the Entra path is complete and ready. Both produce the same `UserContext`, so
nothing downstream depends on which was used.

## 2. The interface

```python
class IdentityProvider(ABC):
    async def validate_token(self, token: str) -> UserContext: ...
    async def dev_login(self, user_id: str) -> str: ...

class UserContext(BaseModel):
    user_id: str
    email: str
    groups: list[str]
```

`groups` is the only field that matters for authorization; `user_id` scopes chat sessions and
labels audit entries.

## 3. Developer Login

**Backend** — `MockIdentityProvider` (`PROVIDER_IDENTITY=mock`).

`dev_login(email)` looks up a seeded persona and mints an HS256 JWT signed with `DEV_JWT_SECRET`:

```json
{ "sub": "hr@example.com", "email": "hr@example.com",
  "groups": ["HR", "AllEmployees"], "iat": 1786028153, "exp": 1786056953 }
```

TTL is 8 hours. `validate_token()` decodes with `algorithms=["HS256"]` and returns a `UserContext`
built from `sub`, `email` and `groups`. An unknown email raises `KeyError`, which the route maps to
`404 Unknown user`.

`DEV_JWT_SECRET` must be non-empty or `build_container()` raises `ConfigurationError` — there is no
implicit default key.

**Frontend** — the persona dropdown on `/login`. Selecting one and pressing Continue calls
`POST /api/v1/auth/dev-login`, then stores the returned token.

The four personas listed in `types/auth.ts` carry display names for the UI only. **The groups
actually granted always come from the dev-login response**, never from that list — the client
cannot grant itself membership by editing an array.

| Email | Display name | Groups |
| --- | --- | --- |
| `admin@example.com` | Admin User | Admin, Finance, HR, AllEmployees |
| `hr@example.com` | HR User | HR, AllEmployees |
| `finance@example.com` | Finance User | Finance, AllEmployees |
| `employee@example.com` | Employee User | AllEmployees |

## 4. Microsoft login

**Frontend** — MSAL (`@azure/msal-browser`, `@azure/msal-react`).

```ts
export const msalConfig: Configuration = {
  auth: {
    clientId: msalClientId,
    authority: `https://login.microsoftonline.com/${msalTenantId}`,
    redirectUri: msalRedirectUri,
  },
  cache: { cacheLocation: "localStorage" },
};
export const msalLoginRequest = { scopes: ["User.Read"] };
```

`loginWithMicrosoft()` calls `loginPopup(msalLoginRequest)`, sets the active account, and returns
`{ idToken, user }`.

### The ID token vs access token decision

**The application stores and sends the ID token, not the access token.** This is the single most
important detail in the Microsoft flow, and getting it wrong produces a token the backend rejects
with a confusing 401.

- `EntraIdentityProvider` validates `audience = AZURE_CLIENT_ID` — the application's own client ID.
- The **ID token** is issued *for this application*, so its `aud` is exactly that client ID. ✅
- The **access token** acquired for `User.Read` is issued *for Microsoft Graph*, so its `aud` is
  the Graph resource. ❌

Sending an access token audienced for Graph to an API that expects itself as the audience fails
signature-and-claims validation. Using the ID token is correct here precisely because the API and
the client are the same app registration, with no separately exposed API scope. If a custom API
scope (`api://{client-id}/access_as_user`) were exposed and requested, an access token audienced
for that scope would be the more conventional choice.

`User.Read` is requested because MSAL requires at least one scope and this one needs no admin
consent. **It is never sent to our backend.**

**Backend** — `EntraIdentityProvider` (`PROVIDER_IDENTITY=entra`) validates:

| Check | Source |
| --- | --- |
| RS256 signature | JWKS at `https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys`, selected by `kid` |
| Issuer | `https://login.microsoftonline.com/{tenant}/v2.0` |
| Audience | `AZURE_CLIENT_ID` |
| Expiry | Enforced by PyJWT |

Then maps claims to `UserContext`:

- `user_id` ← `oid`, falling back to `sub`; missing both is an `InvalidTokenError`.
- `email` ← `email`, then `preferred_username`, then `upn`.
- `groups` ← the `groups` claim, coerced to `[]` if absent or not a list.

Validation is offline after the JWKS fetch. The backend never needs `AZURE_CLIENT_SECRET` — it
validates tokens, it never acquires them.

`dev_login()` raises `NotImplementedError`, so `POST /auth/dev-login` returns 500 under this
provider. Disable Developer Login in the frontend when running against Entra.

## 5. Auth mode configuration

`lib/auth-mode.ts` resolves configuration once at module load:

```ts
export const authMode = resolveAuthMode();                                  // invalid → "hybrid"
export const devLoginEnabled = process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN !== "false";
export const isMicrosoftLoginConfigured = Boolean(msalTenantId && msalClientId);
export const showMicrosoftSection = authMode !== "mock";
export const showDeveloperSection = authMode !== "entra" && devLoginEnabled;
```

| `NEXT_PUBLIC_AUTH_MODE` | Login page shows |
| --- | --- |
| `hybrid` (default) | Both sections, separated by an OR divider |
| `mock` | Developer Login only |
| `entra` | Microsoft only |

`NEXT_PUBLIC_ENABLE_DEV_LOGIN` is **opt-out**: only the literal string `"false"` disables it.

When `showMicrosoftSection` is true but tenant/client IDs are blank, the button renders **disabled
with an inline explanation** rather than silently failing on click. When neither section can
render, the page says so explicitly instead of showing an empty card.

> These are client-side display switches. They do not change what the backend accepts — that is
> governed solely by `PROVIDER_IDENTITY`. The two must be configured consistently.

## 6. Session lifecycle

`hooks/use-auth.tsx` owns all of it.

```ts
interface AuthContextValue {
  user: AuthUser | null;
  authMethod: "dev" | "microsoft" | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  loginDev: (email: string) => Promise<AuthUser>;
  loginMicrosoft: () => Promise<AuthUser>;
  logout: () => Promise<void>;
  clearError: () => void;
}
```

**Storage** — three `localStorage` keys, shared by both methods:

| Key | Contents |
| --- | --- |
| `rag.access_token` | The JWT (dev) or ID token (Microsoft) |
| `rag.user` | Serialized `{ id, email, groups }` |
| `rag.auth_method` | `"dev"` or `"microsoft"` |

Storing the method is what lets restore-on-reload know which path to take.

**Expiry scheduling** — `getJwtExpiryMs()` decodes the payload (no signature verification; it is
used only for timers, never for authorization) and `applySession` arms a timer:

```ts
if (method === "microsoft") {
  // silent refresh 5 minutes before expiry
  setTimeout(() => refreshMicrosoftRef.current(), Math.max(msUntilExpiry - 5 * 60 * 1000, 0));
} else {
  // no refresh endpoint exists for dev-login — hard logout at expiry
  setTimeout(() => clearSession(), Math.max(msUntilExpiry, 0));
}
```

Microsoft sessions refresh silently via `acquireTokenSilent`. Dev sessions cannot — there is no
refresh endpoint — so they log out cleanly at expiry rather than letting the user discover it
through a failed request.

**Restore on reload** — driven by the stored method:

- `"microsoft"` → `restoreMicrosoftSession()` re-acquires a token from MSAL's cache.
  **The stored token is never trusted as-is**; it is always re-acquired, so a token that expired
  while the tab was closed cannot be reinstated.
- `"dev"` → the stored token is restored only if its `exp` is still in the future.

**Logout** — clears local state first, then, for Microsoft, calls `logoutPopup()` inside a
try/catch (a failed popup must not leave the app in a half-signed-in state), then hard-navigates to
`/login` so no cached React state survives.

## 7. Attaching the token

An axios request interceptor adds it to every call:

```ts
apiClient.interceptors.request.use((config) => {
  const token = getStoredToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
```

The response interceptor handles 401 globally: clear the session, toast "Session expired", redirect
to `/login`. So a token that expires mid-session produces one clean redirect rather than a cascade
of failures.

`streamChat()` sets the header manually, since it uses `fetch` rather than axios.

## 8. Authorization from the token

`UserContext.groups` flows into two very different places.

**Retrieval (enforced server-side).** `SearchService.search()` requires `groups` and turns them
into a `SecurityFilter` applied inside the vector store. This is the real boundary — see
[SECURITY.md](SECURITY.md) §3.

**Navigation (UI only).** `isAdmin(user)` checks for the `Admin` group and drives `AdminGuard`,
which hides Dashboard, Documents and Audit Log from non-admins.

```ts
export const ADMIN_GROUP = "Admin";
export function isAdmin(user) { return Boolean(user?.groups.includes(ADMIN_GROUP)); }
```

**`AdminGuard` is a UI gate only.** The corresponding endpoints are not group-scoped, so a
non-admin who calls them directly succeeds. See [SECURITY.md](SECURITY.md) §7.

## 9. Error handling

`classifyError()` maps failures to user-facing messages. MSAL errors are handled by code:

| Condition | Message |
| --- | --- |
| Popup blocked (`popupWindowError`, `emptyWindowError`) | Asks the user to allow popups |
| User cancelled (`userCancelled`, `interactionInProgressCancelled`) | Treated as a benign cancel |
| Other `AuthError` | Generic "Microsoft sign-in failed" |
| Unknown dev-login user | The backend's `Unknown user` detail |
| Network failure | Connection-oriented message |

Nothing surfaces raw exception text to the user, and no error distinguishes "wrong signature" from
"expired" — the backend returns the same opaque 401 for all token failures.

## 10. Switching to Entra

**Backend**

```bash
PROVIDER_IDENTITY=entra
AZURE_TENANT_ID=<tenant-guid>
AZURE_CLIENT_ID=<app-registration-client-id>
```

**Frontend**

```bash
NEXT_PUBLIC_AUTH_MODE=entra
NEXT_PUBLIC_ENABLE_DEV_LOGIN=false
NEXT_PUBLIC_AZURE_TENANT_ID=<tenant-guid>
NEXT_PUBLIC_AZURE_CLIENT_ID=<same-client-id>
NEXT_PUBLIC_AZURE_REDIRECT_URI=https://your-app-domain
```

**App registration**

1. Single-page application platform, with the redirect URI registered.
2. Token configuration → add the **groups** claim (security groups) to the **ID token**.
3. `User.Read` delegated permission (default).
4. `AZURE_CLIENT_ID` must be identical on both sides — the backend validates it as the audience.

**Then map groups to ACL tags.** Entra emits group **object IDs**, not display names, whereas
documents are tagged with names like `HR`. Either tag documents with the group object IDs, or add a
mapping step. This is the most common cause of "everything worked with dev login, but Entra users
retrieve nothing" — and it fails closed, so it is safe but silent.

## 11. Testing

Backend: `test_mock_identity_provider.py` (8 tests — dev-login, validation, expiry, wrong secret)
and `test_entra_identity_provider.py` (11 tests — real RS256 tokens validated against a fake JWKS,
covering issuer/audience/expiry/`kid` mismatches and the group-overage case).

Frontend: `use-auth.test.tsx` (restore, expired-token discard, auto-logout, logout clearing all
three keys), plus three login-page suites covering hybrid, Microsoft-configured and dev-disabled
configurations. `e2e/login.spec.ts` covers the flow in a real browser.
