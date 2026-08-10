# Troubleshooting

Symptom → cause → fix, for the failure modes that actually occur in this system.

**Start here for anything backend-related:**

```bash
curl http://localhost:8000/api/v1/health
```

`providers_configured: false` means a `ConfigurationError`, and `detail` names the exact variables
that are missing. That answers most configuration questions immediately.

**For a specific failed request:** every response carries an `x-request-id` header, which appears in
the matching structured log line and on error states in the UI. Grep for it in
`.dev-logs/backend.log`.

---

## Startup and configuration

### `providers_configured: false`

The message names the missing variables, e.g.:

> `AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_API_KEY, and AZURE_SEARCH_INDEX_NAME must be set when PROVIDER_VECTOR_SEARCH=azure`

Set them in `backend/.env` and restart. Settings are cached with `@lru_cache`, so a reload is
required.

### `DEV_JWT_SECRET must be set when PROVIDER_IDENTITY=mock`

Set it to any non-empty string. There is deliberately no default signing key.

### `ValueError: Connection string missing required connection details.`

`AZURE_STORAGE_CONNECTION_STRING` contains only the account key. It needs the full string:

```
DefaultEndpointsProtocol=https;AccountName=…;AccountKey=…;EndpointSuffix=core.windows.net
```

Copy it from **Storage account → Access keys → Connection string**.

### Every request returns 503

The container failed to build, so `get_container()` raises `ProviderUnavailableError` before
anything else runs. Check `/health` — this is always a configuration problem.

Note the ordering consequence: **an unauthenticated request also returns 503, not 401**, because
the container is resolved before the token is checked.

### `NotImplementedError` / 500 from `/auth/dev-login`

`PROVIDER_IDENTITY=entra` makes `EntraIdentityProvider.dev_login()` raise. Either switch to `mock`
or use Microsoft sign-in, and set `NEXT_PUBLIC_ENABLE_DEV_LOGIN=false` to remove the button.

### `PROVIDER_LLM=openai` raises `NotImplementedError`

That adapter was never written; the switch value is reserved. Use `ollama` or `azure`.

---

## Authentication

### Immediately redirected back to `/login`

Either no token, or an expired one. `AuthGuard` redirects when unauthenticated, and the axios
response interceptor clears the session on any 401.

Check `localStorage`: `rag.access_token`, `rag.user`, `rag.auth_method`. Dev tokens last 8 hours
and have no refresh path — they log out cleanly at expiry by design.

### The Microsoft button is greyed out

`isMicrosoftLoginConfigured` is false because `NEXT_PUBLIC_AZURE_TENANT_ID` or
`NEXT_PUBLIC_AZURE_CLIENT_ID` is blank. The inline text under the button says so. Set both and
restart the dev server (`NEXT_PUBLIC_*` values are inlined at build time).

### Microsoft sign-in succeeds but the API returns 401

Almost always one of:

1. **The access token was sent instead of the ID token.** The backend validates
   `audience = AZURE_CLIENT_ID`, and only the ID token carries that audience. The access token for
   `User.Read` is audienced for Microsoft Graph. `microsoft-auth-service.ts` uses `result.idToken`
   — confirm that has not been changed.
2. **Client ID mismatch** — `NEXT_PUBLIC_AZURE_CLIENT_ID` and the backend's `AZURE_CLIENT_ID` must
   be identical.
3. **Tenant mismatch** — the issuer will not match.
4. **`PROVIDER_IDENTITY` is still `mock`** — an HS256 validator cannot verify an RS256 token.

### Entra users authenticate but retrieve nothing

The `groups` claim is empty or contains values that do not match any document's ACL tags.

- Add the **groups** claim to the **ID token** in the app registration's Token configuration.
- Entra emits group **object IDs**, not display names. Documents tagged `HR` will never match a
  claim of `4f2c…`. Either tag documents with object IDs or add a mapping step.
- With more than ~200 groups, Entra omits `groups` entirely and sends `_claim_sources`;
  `EntraIdentityProvider` coerces that to `[]`. Fails closed — safe, but silent.

Confirm by decoding the token at [jwt.ms](https://jwt.ms) and comparing its `groups` against a
document's `acl_tags` from `GET /api/v1/documents/{id}`.

### Popup blocked

The browser blocked `loginPopup()`. The UI surfaces a specific message; allow popups for the site.

---

## Documents and ingestion

### Status is `failed` — "No extractable text found in document"

The PDF has no text layer — a scan or an image-only export. `LocalPdfParserService` cannot read it.

Set `PROVIDER_DOCUMENT_PARSER=azure` to use Document Intelligence, which OCRs it, then reindex:

```bash
curl -X POST http://localhost:8000/api/v1/documents/{id}/reindex -H "Authorization: Bearer $TOKEN"
```

This is exactly what `sample_docs/onboarding_checklist_scanned.pdf` demonstrates.

### Status is `failed` — "No chunks produced from parsed content"

The parser found text but chunking produced nothing — usually a document that is entirely headings,
or whose text is whitespace after extraction. Inspect it with a local parse before assuming a bug.

### Upload rejected with 422

| Message | Fix |
| --- | --- |
| `acl_tags is required — at least one tag must be provided.` | Select at least one ACL tag |
| `Unsupported file type '.txt' — only .docx, .pdf supported.` | Convert to PDF or DOCX |
| `Filename must not contain path separators.` | Rename the file |

> The upload dialog accepts image extensions client-side (anticipating OCR) that the backend
> rejects. Uploading a `.png` fails at the API with a 422 — that is the backend's list, not a bug in
> the dialog's validation.

### Upload rejected with 413

Over the 50 MB limit (`_MAX_UPLOAD_SIZE_BYTES` in `app/api/v1/documents.py`).

### Upload hangs or times out

Ingestion is synchronous — parse, chunk, embed and index all happen inside the request. A large
document with a slow local embedding model can take minutes.

Watch the status via `GET /api/v1/documents` (the UI polls every 3 s). If it consistently exceeds a
proxy timeout, either raise the timeout or move the pipeline behind a queue.

### Status stays non-terminal forever

The backend probably died mid-pipeline. Check `.dev-logs/backend.log`. Reindex to retry.

---

## Search and chat

### Search returns nothing for content you know exists

Work through these in order:

1. **Is the document `indexed`?** `GET /api/v1/documents` — a `failed` document has no vectors.
2. **Do your groups overlap its ACL tags?** Compare `GET /api/v1/documents/{id}` `acl_tags` against
   your token's groups. No overlap means no results, deliberately with no distinguishable "access
   denied".
3. **Is the score below the threshold?** `RETRIEVAL_NO_MATCH_THRESHOLD` (default `0.50` in code,
   `0.35` in `.env.example`) drops weak matches. It was tuned against Chroma and **must be retuned
   for Azure AI Search**. Lower it temporarily to see raw scores.
4. **Did the embedding provider change without reindexing?** Embeddings from different models are
   not comparable; the index is stale. Reindex everything.

### Chat always answers "I couldn't find that information in the uploaded documents."

Same causes as above — retrieval returned nothing, so the model was never called. Diagnose in the
Search Explorer, which runs the identical `SearchService` with no generation.

### Answers have no Sources footer

Citations are built only from the `[n]` markers the answer actually contains. If the model did not
cite, there is no footer — by design, since showing sources the answer never used would misrepresent
its grounding.

A local model that ignores the citation instruction is the usual cause. `qwen2.5:3b` is small;
Azure OpenAI follows the instruction far more reliably.

### Answers are irrelevant but confident

Threshold too low: unrelated chunks are clearing the floor and entering the prompt. Raise
`RETRIEVAL_NO_MATCH_THRESHOLD`, checking real scores in the Search Explorer.

### Follow-up questions retrieve the wrong thing

Query rewriting failed and fell back to the original message — check the logs for
`Query rewrite failed`. Compare `query` and `rewritten_query` in the audit log to see what retrieval
actually used.

### Chat is slow to start

Expected. The answer is fully generated before the stream begins, so there is **no first-token
latency benefit** — the wait is the full generation. A conversation with history costs two model
calls (rewrite + answer). `qwen2.5:3b` on CPU can take 30–90 seconds; Azure OpenAI is far faster.

### The response arrives all at once

Client-side reveal pacing is set to `instant` in Settings → Streaming speed. Set it to `normal`.

---

## Azure services

### `CannotSearchWithoutSearchableFields`

The Azure AI Search index exists but lacks the expected fields — usually because it was deleted and
recreated empty in the portal while the app was running. The schema is applied once per process and
the handle is cached.

**Restart the backend** to re-apply the schema, then reindex every document (the vectors are gone).

### Cosmos: `Internal server error` on documents, chat or audit endpoints

A container was deleted, or the database does not exist. Containers are created on first use, but
the handle is cached — a container deleted underneath a running app breaks until restart.

Restart the backend; `LazyCosmosContainer` recreates `documents`, `chat_sessions`, `chat_messages`
and `audit_log` with the correct partition keys. **Recreating containers does not restore data.**

If you created them manually, verify the partition keys: `/id`, `/user_id`, `/session_id`,
`/user_id` respectively. A mismatch causes silent lookup failures.

### Azure OpenAI 429

Rate or token limit. Ingestion embeds every chunk of a document in one call, which is the most
likely trigger. Raise the deployment quota, or ingest smaller documents.

### Indexing fails after changing the embedding model

Dimension mismatch. `AzureAISearchService` provisions its vector field at 1536 dimensions
(`text-embedding-3-small`); `nomic-embed-text` produces 768. Recreate the index with matching
dimensions and reindex everything.

### Ollama connection refused

`ollama serve` is not running, or `OLLAMA_BASE_URL` is wrong. Confirm the models are pulled:

```bash
ollama list        # expect nomic-embed-text and qwen2.5:3b
```

Ollama providers retry three times with exponential backoff, so transient failures self-heal;
persistent ones are configuration.

---

## Frontend

### "Backend providers aren't fully configured" banner

`useHealth()` reports `providers_configured: false`. Same fix as the startup section.

### Requests hang, or the dashboard needs a refresh to populate

Check that the proxy target is right. `BACKEND_API_URL` defaults to `http://localhost:8000`; if the
backend is elsewhere, set it in `frontend/.env.local`.

**A production build bakes that value in at build time**, because it is read inside `rewrites()`.
Changing it requires `npm run build` again, not just a restart. In `next dev` it is read per server
start.

### 404 on `/api/v1/...` from the browser

The rewrite is not applying, or the backend is not running. Confirm
`curl http://localhost:8000/api/v1/health` works directly, then check `next.config.ts`.

### Conversation rename / pin / delete did not persist to another device

Correct — those are **browser-local** (`lib/conversation-overlay.ts`). There are no backend
endpoints for them. Deleting hides the conversation on that device only; the session and its audit
trail remain on the server, and the delete dialog says so.

Same for search history, UI settings and document file sizes.

### Storage usage says "Known for N of M documents"

Also correct. The API never returns a file size, so sizes are cached at upload time in
`localStorage` and are only known for documents uploaded from that browser.

---

## Tests

### Ten `test_container.py` failures

`Settings` hardcodes `env_file=".env"`, so pytest reads the real `backend/.env`. On a machine
configured for Azure, tests asserting local providers — and tests asserting `ConfigurationError`
when Azure settings are missing — both fail.

```bash
cp .env .env.backup && cp .env.example .env && uv run pytest; mv .env.backup .env
```

Full explanation: [TESTING.md](TESTING.md) §5. **This is a test-isolation defect, not a product
bug.**

### Playwright: `search.spec.ts` and the citations assertion fail

Those specs need `sample_docs/it_security_policy.pdf` uploaded and indexed in the running
environment. Against an empty knowledge base there is nothing to find. Upload it first.

### Playwright: connection refused

Playwright starts only the frontend. The backend and Ollama must already be running — `./dev.sh`
from the repo root.

---

## Local development

### Port already in use

```bash
./stop.sh                                  # frees 8000 and 3000
netstat -ano | grep ":8000 " | grep LISTENING
taskkill //PID <pid> //F
```

If something else legitimately owns 8000, run the backend on another port and set
`BACKEND_API_URL` accordingly — but note `dev.sh` hardcodes 8000, so start the services separately.

### `dev.sh` does not run

It is a bash script using `netstat` and `taskkill`. Run it from Git Bash on Windows, or start the
two services manually.

### Reset all local state

```bash
rm -rf backend/data          # SQLite database, Chroma index, uploads
```

Everything is recreated on next startup. Documents must be re-uploaded.
