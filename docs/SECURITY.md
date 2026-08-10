# Security

The security model as implemented — including, in §7, the parts that are not yet enforced.

---

## 1. Model in one paragraph

Every request carries a bearer token. An `IdentityProvider` validates it and produces a
`UserContext` containing the caller's group membership. Retrieval takes those groups as a required
argument and enforces them inside the vector search adapter, so a chunk the user may not see can
never reach a prompt or a response. Every search and chat turn is recorded in an audit log with the
query, the retrieved chunk IDs and the latency.

The boundary that is fully enforced is **retrieval**. The boundary that is not yet enforced is
**resource metadata** — see §7.

## 2. Authentication

`get_current_user()` (`app/core/security.py`) is a FastAPI dependency on every route except
`/health` and `/auth/dev-login`:

```python
if credentials is None:
    raise HTTPException(status_code=401, detail="Missing bearer token")
try:
    user = await container.identity.validate_token(credentials.credentials)
except Exception:
    raise HTTPException(status_code=401, detail="Invalid or expired token") from None
request.state.user_id = user.user_id
return user
```

The `except Exception` is deliberate. `IdentityProvider` is provider-agnostic, so the exception
types a concrete implementation raises are not enumerable here; and every failure mode — bad
signature, expired, wrong audience, malformed — must produce the same opaque 401. Distinguishing
them would tell an attacker which part of a forged token to fix. The `from None` suppresses the
chained cause so the original error cannot leak into a traceback surfaced to the client.

### Mock identity provider

For local development and demos (`PROVIDER_IDENTITY=mock`). HS256, signed with `DEV_JWT_SECRET`,
8-hour TTL, four seeded personas:

| Email | Groups |
| --- | --- |
| `admin@example.com` | Admin, Finance, HR, AllEmployees |
| `hr@example.com` | HR, AllEmployees |
| `finance@example.com` | Finance, AllEmployees |
| `employee@example.com` | AllEmployees |

`DEV_JWT_SECRET` is mandatory — `build_container()` raises `ConfigurationError` if it is blank,
so there is no way to accidentally run with an empty or default signing key.

**This provider is a development tool, not a weakened production mode.** Anyone who can reach
`POST /api/v1/auth/dev-login` can obtain a token for any seeded persona, including the one holding
`Admin`, with no credential whatsoever. Set `PROVIDER_IDENTITY=entra` in any environment that is
not a local machine, and set `NEXT_PUBLIC_ENABLE_DEV_LOGIN=false` to remove the UI affordance.

> Note that `NEXT_PUBLIC_ENABLE_DEV_LOGIN=false` only hides the button. The endpoint itself remains
> reachable while `PROVIDER_IDENTITY=mock`. The switch that actually closes it is
> `PROVIDER_IDENTITY=entra`, which makes `dev_login()` raise.

### Microsoft Entra ID

For production (`PROVIDER_IDENTITY=entra`). `EntraIdentityProvider` validates RS256 tokens against
the tenant's published JWKS:

- **Signature** — verified against the key identified by the token's `kid`, fetched from
  `https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys`.
- **Issuer** — must be `https://login.microsoftonline.com/{tenant}/v2.0`.
- **Audience** — must equal `AZURE_CLIENT_ID`.
- **Expiry** — enforced by PyJWT.

Identity is taken from `oid` (falling back to `sub`), email from `email` / `preferred_username` /
`upn`, and groups from the `groups` claim. Validation is offline after the JWKS fetch — no
introspection call per request.

The backend never needs `AZURE_CLIENT_SECRET`: it only *validates* tokens, it never acquires them.
The secret exists in the configuration surface for confidential-client scenarios the frontend might
need, and is not read by the backend.

See [AUTHENTICATION.md](AUTHENTICATION.md) for the client-side flows.

## 3. Security trimming

The core mechanism, in three parts.

**1. ACL tags are attached at upload and copied onto every chunk.** Upload requires at least one
tag (422 otherwise), and `ChunkingService` copies `acl_tags` onto each `Chunk`. Filtering therefore
happens on data already inside the vector store, with no join back to document metadata at query
time.

**2. Group membership becomes a provider-agnostic filter.**

```python
def build_filter(groups: list[str]) -> SecurityFilter:
    return SecurityFilter(any_of_tags=list(groups))
```

Semantics: **any tag overlap**. A chunk is visible when at least one of the user's groups appears
in its tags. One definition, shared by every adapter, so ACL behaviour cannot drift between local
and Azure.

**3. The filter is enforced inside the vector search adapter, and `top_k` is applied after it.**

Azure AI Search — a genuine pre-filter:

```python
raw_results = await self._client.search(
    search_text=None,
    vector_queries=[vector_query],
    vector_filter_mode=VectorFilterMode.PRE_FILTER,
    filter=_build_acl_filter(acl_filter.any_of_tags),
    ...
)
```

`PRE_FILTER` excludes unauthorized chunks from the kNN candidate set itself — never fetched, never
scored, never ranked.

Chroma cannot express this natively: its metadata values must be scalar, so `acl_tags` is stored as
a comma-joined string, and its `where` operators cannot test "does this CSV field intersect this
list of groups". `ChromaVectorSearchService` therefore over-fetches `max(top_k * 20, 50)` candidates
and filters them in Python before taking `top_k`.

**The guarantee is identical either way** — unauthorized chunks never reach the caller, never enter
a prompt, and `top_k` is honoured *after* filtering. What differs is that under Chroma those chunks
are fetched and scored inside the process before being discarded. That is acceptable for a local
development store; the Azure adapter is the one that carries a production security argument.

What both adapters avoid is the naive alternative — retrieve exactly `top_k`, then drop what the
user may not see — which is wrong twice over: it silently degrades result counts (ask for 5,
discard 4, return 1), and it leaks, because counts and scores would vary with content the caller
cannot read.

### Why it cannot be bypassed

```python
async def search(self, query: str, groups: list[str], top_k: int | None = None) -> list[SearchResult]:
```

`groups` is required on `SearchService.search()` and on `VectorSearchService.search()`. There is no
default, no `None` fallback, and no unfiltered overload anywhere in the codebase. A call site that
has not established who the caller is cannot construct a valid call. Security trimming is not a
step that could be forgotten — it is a parameter that must be supplied.

`test_security_trimming.py` verifies this end-to-end across the HR, Finance and Employee personas.

### What an unauthorized user sees

Nothing distinguishable. Retrieval returns an empty list, chat answers "I couldn't find that
information in the uploaded documents.", and search shows no results — exactly as if the content
did not exist. A distinct "access denied" would confirm that a matching document exists, which is
precisely the fact the ACL is meant to conceal.

## 4. Authorization surfaces

| Surface | Enforced? | Where |
| --- | --- | --- |
| Chunk retrieval (search + chat) | **Yes** | Pre-filter in the vector store |
| Chat session listing | **Yes** | Scoped to `UserContext.user_id` |
| Chat message reading | **Yes** | Ownership checked before returning |
| Document metadata (list/get) | **No** | Authenticated only |
| Document mutation (delete/reindex/upload) | **No** | Authenticated only |
| Audit log | **No** | Authenticated only |

## 5. Audit logging

Every security-relevant action appends an `AuditEntry`:

| Action | Recorded on |
| --- | --- |
| `chat.query` | Every chat turn |
| `search.query` | Every search |
| `document.upload` | Upload |
| `document.delete` | Delete |
| `document.reindex` | Reindex |

Fields: `id`, `user_id`, `action`, `timestamp`, `resource_id`, `detail`, `query`,
`rewritten_query`, `retrieved_chunk_ids`, `answer_snippet` (200 chars), `latency_ms`.

Recording `retrieved_chunk_ids` — not just "a search happened" — is what makes the log evidentiary.
It lets an auditor reconstruct exactly which excerpts were surfaced to which user at what time,
which is what demonstrating security trimming actually requires.

Both `query` and `rewritten_query` are stored, so a reviewer can see what the user asked *and* what
was actually sent to retrieval.

**Limitations:** the log is append-only by convention, not enforcement — there is no delete
endpoint, but neither is there tamper-evidence such as hash chaining or write-once storage. Failed
authentication attempts are **not** audit-logged (they appear in application logs only). And the
log is readable by any authenticated user (§7).

## 6. Data protection

**Secrets.** Only variable *names* appear in the repository. Values live in `.env` (gitignored via
`.env` / `.env.*` with `!.env.example`) or Azure Key Vault. When `AZURE_KEY_VAULT_URL` is set,
`load_secrets_into_env()` populates the process environment via `DefaultAzureCredential` before
`Settings` is read, so a secret from Key Vault is indistinguishable from one in `.env` to the rest
of the app.

> The working tree's `backend/.env` currently contains live Azure keys. It is gitignored and has
> never been committed — verify that before sharing the repository, and rotate the keys if it ever
> leaves the machine.

**In transit.** Azure SDK calls use HTTPS. The Next.js proxy talks to the backend over plain HTTP
on localhost in development; a real deployment must terminate TLS in front of both processes.

**At rest.** Azure Blob Storage, Cosmos DB and AI Search encrypt at rest by default. Local
SQLite, Chroma and the uploads directory are **not** encrypted — they are development stores and
should not hold real data.

**In logs.** The audit log deliberately records queries and a 200-character answer snippet, which
may contain sensitive content — treat it as sensitive itself. Application logs record request IDs,
user IDs, paths and latencies, but not tokens or request bodies.

**Path traversal.** Upload filenames are rejected if they contain `/` or `\` or are `.`/`..`, and
`LocalFilesystemStorageService` independently resolves and validates paths. Two layers, because the
filename becomes part of a storage path.

**Client-side storage.** The JWT lives in `localStorage`, which is readable by any script running
on the origin, making it vulnerable to XSS. This is a deliberate simplification: the alternative is
an `HttpOnly` cookie, which would require CSRF protection and a different login flow. Note it as a
production hardening item.

## 7. Known gaps

Stated plainly, because a team taking this over needs them up front.

### 7.1 The audit log is not restricted to administrators

`GET /api/v1/admin/audit-log` requires authentication only. There is no `require_admin` dependency
anywhere in the backend, and no group check inside the handler. **Any authenticated user can read
the entire audit log**, including with an arbitrary `?user_id=` filter — that is, they can read
other users' queries and answer snippets.

The `Admin` group exists only as a mock persona group and as a frontend gate (`isAdmin()` in
`types/auth.ts`, `AdminGuard`). `AdminGuard`'s own comment says so: *"This is a UI-level gate only;
the underlying data endpoints aren't group-scoped."*

**Impact:** an authenticated non-admin who calls the API directly — trivial, since the token is in
their own `localStorage` — reads everyone's search and chat history.

**Fix:** add a `require_admin` dependency asserting `"Admin" in user.groups` and apply it to the
admin router.

### 7.2 Document endpoints do not check ACL tags

`GET /documents`, `GET /documents/{id}`, `DELETE /documents/{id}` and `POST /documents/{id}/reindex`
require authentication but never compare the caller's groups to `Document.acl_tags`.
`UnauthorizedDocumentAccessError` is defined and mapped to 403 — and never raised.

**Impact:** any authenticated user can enumerate every document's filename, ACL tags, uploader and
status, and can **delete or reindex any document**. Chunk *content* is still protected by retrieval
trimming, so this is metadata disclosure plus unauthorized mutation, not content disclosure.

**Fix:** filter `list()` by the caller's groups (`DocumentMetadataRepository.list()` already accepts
an `acl_tags` argument that no caller passes), and raise `UnauthorizedDocumentAccessError` from
`get`/`delete`/`reindex` when there is no overlap. Restrict mutation to `Admin`.

### 7.3 Other gaps

- **No rate limiting.** Nothing throttles login attempts, uploads, searches or chat turns.
- **No CSRF protection.** Not currently exploitable — auth is a bearer token from `localStorage`,
  not an ambient cookie — but it becomes required the moment cookies are adopted.
- **No security headers.** No CSP, HSTS, `X-Content-Type-Options` or frame-ancestors policy.
- **Uploads are not virus-scanned**, and only extension-validated, not content-sniffed.
- **Failed logins are not audit-logged.**
- **No token revocation.** A dev-login token is valid for its full 8 hours; there is no
  denylist.
- **Group claim overage is silently empty.** Entra omits `groups` and sends `_claim_sources` when a
  user is in more than ~200 groups; `EntraIdentityProvider` coerces a missing/non-list claim to
  `[]`. That fails **closed** (the user sees nothing) rather than open, which is the right
  direction, but it presents as "search returns nothing" and is worth knowing about. Configuring
  the app registration to emit only group claims relevant to this application avoids it.

## 8. Production hardening checklist

- [ ] `PROVIDER_IDENTITY=entra`; `NEXT_PUBLIC_ENABLE_DEV_LOGIN=false`
- [ ] Add `require_admin` to the admin router (§7.1)
- [ ] Enforce document ACLs on list/get/delete/reindex (§7.2)
- [ ] Secrets in Key Vault via `AZURE_KEY_VAULT_URL`; rotate anything that was ever in a local `.env`
- [ ] TLS in front of both processes; HSTS
- [ ] Rate limiting on `/auth/dev-login`, `/chat`, `/search`, `/documents/upload`
- [ ] Security headers, including a CSP
- [ ] Virus scanning on upload
- [ ] Audit failed authentication attempts
- [ ] Ship application and audit logs to a retained, access-controlled store
- [ ] Re-tune `RETRIEVAL_NO_MATCH_THRESHOLD` against the production vector store
- [ ] Review Entra group claims configuration for the overage case (§7.3)
