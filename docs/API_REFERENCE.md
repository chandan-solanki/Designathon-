# API Reference

Complete reference for the FastAPI backend. Every endpoint that exists is documented here; nothing
else exists.

- **Base URL (local):** `http://localhost:8000`
- **All routes are prefixed** `/api/v1`
- **Interactive docs:** `/docs` (Swagger UI), `/redoc`, `/openapi.json`
- **From the browser:** the frontend calls same-origin `/api/v1/*`, which Next.js rewrites to the
  backend. The API has **no CORS middleware**, so calling it cross-origin from a browser will fail.

---

## Authentication

All endpoints except `GET /api/v1/health` and `POST /api/v1/auth/dev-login` require:

```
Authorization: Bearer <token>
```

The token is validated by the active `IdentityProvider` — HS256 for `PROVIDER_IDENTITY=mock`,
RS256 against the Entra tenant JWKS for `entra`. Failures:

| Condition | Status | Body `message` |
| --- | --- | --- |
| No `Authorization` header | 401 | `Missing bearer token` |
| Malformed, expired or wrong-signature token | 401 | `Invalid or expired token` |

> The provider container is resolved **before** the token is checked. If the backend is
> misconfigured, an unauthenticated request returns `503`, not `401`.

## Error envelope

Every error, from every handler, has the same shape:

```json
{
  "error": "DocumentNotFoundError",
  "message": "Document not found: 5f2c…",
  "detail": "Document not found: 5f2c…",
  "request_id": "0c2a9f7e-1b4d-4a3c-9a10-6f7f2d5e4b11"
}
```

- `error` — a stable code. For domain failures it is the concrete exception class name (so
  provider errors surface as e.g. `AzureAISearchServiceError`); for HTTP errors it is derived from
  the status (`Unauthorized`, `NotFound`, `ValidationError`, `PayloadTooLarge`, …), falling back to
  `HTTPError`.
- `detail` — preserved for backward compatibility with the frontend. It is a string for most
  errors, and a **list of pydantic error objects** for 422 validation failures.
- `request_id` — also returned in the `x-request-id` response header and present on the matching
  server log line.

### Status code mapping

| Exception | Status |
| --- | --- |
| `DocumentNotFoundError`, `ConversationNotFoundError` | 404 |
| `UnauthorizedDocumentAccessError` | 403 *(defined but never raised — see [SECURITY.md](SECURITY.md))* |
| `EmbeddingProviderError`, `VectorSearchError`, `LLMGenerationError`, `StorageProviderError`, `DocumentIntelligenceError` | 502 |
| `ProviderUnavailableError` | 503 |
| `ConfigurationError` | 500 |
| `RequestValidationError` | 422 |
| Any unhandled exception | 500 |

## Endpoint summary

| Method | Path | Auth | Success |
| --- | --- | --- | --- |
| GET | `/api/v1/health` | none | 200 |
| POST | `/api/v1/auth/dev-login` | none | 200 |
| POST | `/api/v1/documents/upload` | required | 201 |
| GET | `/api/v1/documents` | required | 200 |
| GET | `/api/v1/documents/{document_id}` | required | 200 |
| DELETE | `/api/v1/documents/{document_id}` | required | 204 |
| POST | `/api/v1/documents/{document_id}/reindex` | required | 200 |
| GET | `/api/v1/admin/audit-log` | required | 200 |
| POST | `/api/v1/search` | required | 200 |
| POST | `/api/v1/chat` | required | 200 (SSE) |
| GET | `/api/v1/chat/sessions` | required | 200 |
| GET | `/api/v1/chat/sessions/{session_id}/messages` | required | 200 |

> **No endpoint enforces group membership.** `/api/v1/admin/audit-log` requires authentication
> only — any authenticated user can read it, including with an arbitrary `user_id` filter. The
> document endpoints do not check `acl_tags` either. This is a known gap, documented in
> [SECURITY.md](SECURITY.md) §7.

---

## `GET /api/v1/health`

Liveness plus provider-wiring status. Always returns 200, even when providers failed to build —
that is what makes it useful as a diagnostic.

**Authentication:** none. **Parameters:** none.

**Response `200`**

| Field | Type | Notes |
| --- | --- | --- |
| `status` | `string` | Always `"ok"` |
| `providers_configured` | `boolean` | `false` when the container failed to build |
| `detail` | `string \| null` | The `ConfigurationError` message when `providers_configured` is `false` |

```bash
curl http://localhost:8000/api/v1/health
```

```json
{ "status": "ok", "providers_configured": true, "detail": null }
```

Misconfigured:

```json
{
  "status": "ok",
  "providers_configured": false,
  "detail": "AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_API_KEY, and AZURE_SEARCH_INDEX_NAME must be set when PROVIDER_VECTOR_SEARCH=azure (see backend/.env.example)."
}
```

---

## `POST /api/v1/auth/dev-login`

Issues a token for a seeded demo persona. Only meaningful with `PROVIDER_IDENTITY=mock`.

**Authentication:** none.

**Request body**

| Field | Type | Validation |
| --- | --- | --- |
| `email` | `string` | `min_length=1` |

**Response `200`**

| Field | Type | Notes |
| --- | --- | --- |
| `access_token` | `string` | HS256 JWT, 8-hour TTL |
| `token_type` | `string` | `"bearer"` |
| `user.id` | `string` | The persona's ID (its email) |
| `user.groups` | `string[]` | Authoritative group list |

**Errors:** `404 NotFound` — `Unknown user` for an unseeded email. `503` if providers are not
configured.

> With `PROVIDER_IDENTITY=entra`, `EntraIdentityProvider.dev_login()` raises `NotImplementedError`,
> which is unhandled and surfaces as **500 `InternalServerError`**. Disable Developer Login in the
> frontend (`NEXT_PUBLIC_ENABLE_DEV_LOGIN=false`) when running against Entra.

```bash
curl -X POST http://localhost:8000/api/v1/auth/dev-login \
  -H "Content-Type: application/json" \
  -d '{"email":"hr@example.com"}'
```

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9…",
  "token_type": "bearer",
  "user": { "id": "hr@example.com", "groups": ["HR", "AllEmployees"] }
}
```

Seeded personas: `admin@example.com` (Admin, Finance, HR, AllEmployees), `hr@example.com`
(HR, AllEmployees), `finance@example.com` (Finance, AllEmployees), `employee@example.com`
(AllEmployees).

---

## `POST /api/v1/documents/upload`

Uploads a file and runs the full ingestion pipeline **synchronously**, so the returned `status` is
the real outcome rather than an acknowledgement.

**Authentication:** required. **Content type:** `multipart/form-data`.

**Form fields**

| Field | Type | Validation |
| --- | --- | --- |
| `file` | file | `.pdf` or `.docx`; ≤ 50 MB; filename must not contain `/` or `\`, and must not be `.` or `..` |
| `acl_tags` | repeated string | At least one non-blank value after trimming |

Each `acl_tags` value is a group name. A user retrieves a chunk when **any** of their groups
appears in the document's tags.

**Response `201`**

| Field | Type |
| --- | --- |
| `document_id` | `string` (UUID) |
| `filename` | `string` |
| `status` | `DocumentStatus` |

`DocumentStatus` is one of `uploaded`, `parsing`, `chunking`, `embedding`, `indexed`, `failed`.

**Errors**

| Status | `message` |
| --- | --- |
| 422 | `acl_tags is required — at least one tag must be provided.` |
| 422 | `A valid filename is required.` |
| 422 | `Filename must not contain path separators.` |
| 422 | `Unsupported file type '.txt' — only .docx, .pdf supported.` |
| 413 | `File exceeds the 50MB upload limit.` |
| 502 | Parsing, embedding, indexing or storage provider failure |

A document whose pipeline fails is still persisted, with `status: "failed"` and `error_message`
readable via `GET /api/v1/documents/{id}`. Two cases end as `failed` **without** an HTTP error,
returning 201: no extractable text (a scan needing OCR) and zero chunks produced.

```bash
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@sample_docs/it_security_policy.pdf" \
  -F "acl_tags=AllEmployees" \
  -F "acl_tags=HR"
```

```json
{
  "document_id": "1f0a2c7e-9b5d-4d21-8f3a-2c9e7b1d4a55",
  "filename": "it_security_policy.pdf",
  "status": "indexed"
}
```

> The frontend's upload dialog accepts a wider extension list than the backend —
> `pdf, doc, docx, png, jpg, jpeg, tif, tiff`. Everything other than `.pdf` and `.docx` is rejected
> by the API with a 422. That client-side list anticipates Document Intelligence's OCR support and
> is currently more permissive than the backend.

---

## `GET /api/v1/documents`

Lists all documents. **Not** filtered by the caller's groups.

**Authentication:** required. **Parameters:** none.

**Response `200`** — array of:

| Field | Type |
| --- | --- |
| `id` | `string` |
| `filename` | `string` |
| `status` | `DocumentStatus` |
| `uploaded_at` | `string` (ISO-8601) |

```json
[
  { "id": "1f0a…", "filename": "it_security_policy.pdf", "status": "indexed",
    "uploaded_at": "2026-08-06T17:22:41.512000Z" }
]
```

---

## `GET /api/v1/documents/{document_id}`

Full metadata for one document, including ACL tags and any failure reason.

**Authentication:** required. **Path parameter:** `document_id` (string).

**Response `200`**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | `string` | |
| `filename` | `string` | |
| `content_type` | `string` | As sent by the client, or `application/octet-stream` |
| `storage_uri` | `string` | Blob or filesystem URI |
| `acl_tags` | `string[]` | Groups permitted to retrieve this document's chunks |
| `status` | `DocumentStatus` | |
| `uploaded_by` | `string` | `UserContext.user_id` of the uploader |
| `uploaded_at` | `string` (ISO-8601) | |
| `updated_at` | `string` (ISO-8601) | Advances on every status change |
| `error_message` | `string \| null` | Populated when `status` is `failed` |

**Errors:** `404 DocumentNotFoundError` — `Document not found: {id}`.

---

## `DELETE /api/v1/documents/{document_id}`

Removes the document from all three stores: vectors first, then the stored file, then metadata.

**Authentication:** required. **Response:** `204 No Content`, empty body.

**Errors:** `404` unknown ID; `502` vector store or storage failure.

Deleting a missing file or missing vectors is a no-op, so a partially-failed earlier delete can be
retried safely.

---

## `POST /api/v1/documents/{document_id}/reindex`

Re-runs parse → chunk → embed → index from the already-stored bytes. No re-upload. Existing
vectors for the document are purged first, so shifting section boundaries cannot strand stale
chunks.

**Authentication:** required. **Body:** none.

**Response `200`**

| Field | Type |
| --- | --- |
| `document_id` | `string` |
| `filename` | `string` |
| `status` | `DocumentStatus` |

**Errors:** `404` unknown ID; `502` provider failure. As with upload, the document is marked
`failed` before the error propagates.

---

## `GET /api/v1/admin/audit-log`

Lists audit entries, newest first.

**Authentication:** required. **Not restricted to administrators** — see the note above.

**Query parameters**

| Name | Type | Default | Validation |
| --- | --- | --- | --- |
| `user_id` | `string` | `null` | Optional exact-match filter |
| `limit` | `integer` | `100` | `> 0`, `<= 1000` |

**Response `200`** — array of:

| Field | Type | Notes |
| --- | --- | --- |
| `id` | `string` | |
| `user_id` | `string` | |
| `action` | `string` | `document.upload`, `document.delete`, `document.reindex`, `search.query`, `chat.query` |
| `timestamp` | `string` (ISO-8601) | |
| `resource_id` | `string \| null` | Document ID or chat session ID |
| `detail` | `string \| null` | Free-form, e.g. `filename=policy.pdf status=indexed` |
| `query` | `string \| null` | The user's original text (search and chat only) |
| `rewritten_query` | `string \| null` | The standalone query used for retrieval (chat only) |
| `retrieved_chunk_ids` | `string[]` | Exactly what retrieval returned |
| `answer_snippet` | `string \| null` | First 200 characters of the answer (chat only) |
| `latency_ms` | `number \| null` | End-to-end server time |

```bash
curl "http://localhost:8000/api/v1/admin/audit-log?limit=50&user_id=hr@example.com" \
  -H "Authorization: Bearer $TOKEN"
```

---

## `POST /api/v1/search`

Retrieval with no generation. Useful for verifying what the knowledge base returns for a query,
and for demonstrating security trimming directly.

**Authentication:** required.

**Request body**

| Field | Type | Validation |
| --- | --- | --- |
| `query` | `string` | `min_length=1`, `max_length=2000` |
| `top_k` | `integer \| null` | Optional. `> 0`, `<= 100`. Defaults to `RETRIEVAL_TOP_K` (5) |

**Response `200`**

| Field | Type |
| --- | --- |
| `query` | `string` (echoed) |
| `results` | array (below) |

Each result:

| Field | Type | Notes |
| --- | --- | --- |
| `chunk_id` | `string` | |
| `document_id` | `string` | Resolve to a filename via `GET /api/v1/documents` |
| `score` | `number` | Similarity; higher is better |
| `text` | `string` | The chunk text |
| `page_number` | `integer \| null` | |
| `section_heading` | `string \| null` | |

Results scoring below `RETRIEVAL_NO_MATCH_THRESHOLD` are dropped, so `results` can legitimately be
empty. An empty array is also what a user sees when matching content exists but is tagged for
groups they are not in — there is deliberately no distinguishable "access denied" response.

```bash
curl -X POST http://localhost:8000/api/v1/search \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"query":"password requirements","top_k":3}'
```

```json
{
  "query": "password requirements",
  "results": [
    {
      "chunk_id": "8c1b…", "document_id": "1f0a…", "score": 0.7421,
      "text": "Passwords must be at least 14 characters…",
      "page_number": 2, "section_heading": "Password Policy"
    }
  ]
}
```

**Errors:** `422` blank or over-long query, or `top_k` out of range; `502` embedding or vector
search failure.

---

## `POST /api/v1/chat`

Runs one full RAG turn and streams the result as Server-Sent Events.

**Authentication:** required (resolved as a dependency, so a 401 is returned as a normal JSON
error before any stream bytes are written).

**Request body**

| Field | Type | Validation |
| --- | --- | --- |
| `message` | `string` | `min_length=1`, `max_length=8000` |
| `session_id` | `string \| null` | Omit on the first message; the backend generates one and returns it in the terminal `citations` event. Pass it back on follow-ups. |

**Response `200`** — `Content-Type: text/event-stream`, with `Cache-Control: no-cache` and
`X-Accel-Buffering: no`.

Two event types, in order:

```
event: token
data: {"token":"Passwords must be at least 14 char"}

event: token
data: {"token":"acters and rotated every 90 days [1]."}

event: citations
data: {"citations":[{"document_id":"1f0a…","filename":"it_security_policy.pdf","page_number":2,"section_heading":"Password Policy"}],"session_id":"3fa85f64-…"}
```

- `token` — the answer sliced into 40-character pieces. Concatenating every `token` value
  reproduces the answer exactly. Zero `token` events are emitted for an empty answer.
- `citations` — exactly one, always last. Each citation has `document_id`, `filename`,
  `page_number` and `section_heading`.

There is no `id:`, no `retry:`, and no `[DONE]` sentinel. The stream ends when the connection
closes.

> **The answer is fully generated before the response begins.** These frames replay a completed
> string rather than live model output, so provider failures surface as ordinary JSON error
> envelopes rather than truncated streams. See [CHAT_PIPELINE.md](CHAT_PIPELINE.md) §6.

Because `EventSource` cannot send a request body or an `Authorization` header, clients must use
`fetch` (or an equivalent) and parse the frames themselves.

```bash
curl -N -X POST http://localhost:8000/api/v1/chat \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"message":"What is the password policy?"}'
```

**Errors:** `422` blank or over-long message; `502` embedding, retrieval or generation failure;
`503` providers unavailable.

---

## `GET /api/v1/chat/sessions`

Lists the caller's chat sessions. Always scoped to `UserContext.user_id`.

**Authentication:** required. **Parameters:** none.

**Response `200`** — array of:

| Field | Type | Notes |
| --- | --- | --- |
| `id` | `string` | |
| `title` | `string \| null` | The opening message, truncated to 60 characters |
| `created_at` | `string` (ISO-8601) | |
| `updated_at` | `string` (ISO-8601) | Touched on every turn |

> There is **no** endpoint to rename, delete or create a session directly. Sessions are created
> implicitly by `POST /api/v1/chat`. The rename, pin, delete and duplicate actions in the UI are
> browser-local only.

---

## `GET /api/v1/chat/sessions/{session_id}/messages`

Returns a session's messages in order.

**Authentication:** required. Ownership is verified against the caller's session list first.

**Path parameter:** `session_id` (string).

**Query parameters**

| Name | Type | Default | Validation |
| --- | --- | --- | --- |
| `limit` | `integer` | `100` | `> 0`, `<= 1000` |

**Response `200`** — array of:

| Field | Type | Notes |
| --- | --- | --- |
| `id` | `string` | |
| `role` | `string` | `system`, `user` or `assistant` |
| `content` | `string` | For user turns, exactly what was typed — never the rewritten query |
| `citations` | array | `document_id`, `filename`, `page_number`, `section_heading` |
| `created_at` | `string` (ISO-8601) | |

**Errors:** `404 ConversationNotFoundError` — `Chat session not found`, returned both for an
unknown session and for one belonging to another user (the two are deliberately indistinguishable).

---

## Data types

**`DocumentStatus`** — `uploaded` → `parsing` → `chunking` → `embedding` → `indexed`, or `failed`
from any stage.

**`MessageRole`** — `system`, `user`, `assistant`.

**Citation** (as returned by the API) — `document_id`, `filename`, `page_number`,
`section_heading`. The internal `Citation` model also carries `number` and `source_uri`; both are
dropped at the API boundary. The `[n]` markers remain inline in the answer text, and clients map
them to citations by array position.

## Client examples

```bash
# Authenticate and store the token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/dev-login \
  -H "Content-Type: application/json" -d '{"email":"admin@example.com"}' \
  | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Upload, then chat about it
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@sample_docs/it_security_policy.pdf" -F "acl_tags=AllEmployees"

curl -N -X POST http://localhost:8000/api/v1/chat \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"message":"Summarize the password policy."}'
```

```python
import httpx

async with httpx.AsyncClient(base_url="http://localhost:8000/api/v1") as client:
    login = await client.post("/auth/dev-login", json={"email": "hr@example.com"})
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    async with client.stream("POST", "/chat", headers=headers,
                             json={"message": "What is the leave policy?"}) as response:
        async for line in response.aiter_lines():
            if line.startswith("data: "):
                print(line[6:])
```
