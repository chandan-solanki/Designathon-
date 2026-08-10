# System Design

A high-level view of the whole system: what each part is responsible for, how they interact, and
the design decisions behind each boundary. [ARCHITECTURE.md](ARCHITECTURE.md) covers the backend's
internal structure in depth; this document covers the system as a whole.

---

## 1. Shape of the system

Three processes and a set of backing services:

| Process | Responsibility |
| --- | --- |
| Browser (Next.js client) | All UI. Holds a token in `localStorage`, calls same-origin `/api/v1/*`. |
| Next.js server | One rewrite rule proxying `/api/*` to FastAPI. No business logic. |
| FastAPI backend | Every RAG operation: ingestion, retrieval, generation, persistence, authorization. |

Backing services are chosen at startup by the `PROVIDER_*` switches: either the local set (Ollama,
Chroma, SQLite, filesystem, mock identity) or the Azure set (Azure OpenAI, AI Search, Cosmos DB,
Blob Storage, Document Intelligence, Entra ID).

**Why the backend owns everything.** An earlier plan put chat and auth in Next.js Route Handlers
calling Azure SDKs directly, to save a network hop. That was rejected during implementation for
one reason that outweighs the hop: security trimming has to be enforced in exactly one place. Two
implementations of "which documents may this user see" — one in Python for ingestion and admin,
one in TypeScript for chat — is two places to get it wrong and two places to keep in sync. The
current split makes the frontend replaceable and leaves a single authorization path.

## 2. Frontend

Next.js 15 App Router, React 19, TypeScript, Tailwind v4.

- **Route groups.** Everything authenticated lives under `app/(app)/`, which wraps children in
  `AuthGuard` plus the persistent shell (sidebar, status banner, mobile top bar). `/login` sits
  outside that group.
- **Server-side surface.** One `rewrites()` rule. No Route Handlers, no Server Actions, no
  `middleware.ts`. All gating is client-side.
- **Data fetching.** TanStack React Query for reads and mutations (`staleTime: 30s`, `retry: 1`,
  no refetch on window focus). An axios instance with `baseURL: "/api/v1"` attaches the bearer
  token in a request interceptor and, on any 401, clears the session and redirects to `/login`.
- **Streaming.** The chat endpoint is the one place axios is bypassed: `EventSource` cannot send a
  POST body or an `Authorization` header, so `streamChat()` uses `fetch` and parses the SSE frames
  by hand from the response reader.
- **Client-only state.** Conversation rename/pin/hide/duplicate, search history, UI preferences and
  uploaded-file sizes live in `localStorage` because no backend endpoint exists for them. Each is
  scoped by user ID where it is user-specific, so two personas on one browser do not see each
  other's data.

Detail: [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md).

## 3. Backend

FastAPI, async throughout, four layers (API → domain → providers, with core as the composition
root). Six routers mounted under `/api/v1`. One middleware. Four exception handlers producing a
single JSON envelope.

The application always starts, even when misconfigured: if `build_container()` raises
`ConfigurationError`, the app boots with `container = None`, reports the reason from
`GET /api/v1/health`, and returns `503` from provider-backed routes. Health checks stay meaningful
instead of the container entering a crash loop.

Detail: [BACKEND_GUIDE.md](BACKEND_GUIDE.md).

## 4. Azure services

Each maps to exactly one port, so each can be adopted independently.

| Service | Port it satisfies | Used for |
| --- | --- | --- |
| Azure OpenAI | `EmbeddingService`, `LLMService` | Chunk/query embeddings; answer and rewrite generation |
| Azure AI Search | `VectorSearchService` | Vector index, ACL pre-filtering before kNN, deletion by document |
| Azure Blob Storage | `StorageService` | Original uploaded bytes |
| Azure AI Document Intelligence | `DocumentParserService` | Text and structure from PDF/DOCX, including scans |
| Azure Cosmos DB (NoSQL) | The three repositories | Document metadata, chat history, audit log |
| Microsoft Entra ID | `IdentityProvider` | Token validation and group claims |
| Azure Key Vault | — (config) | Loads secrets into the process environment before settings are read |

Application Insights is present as a configuration variable only; nothing is instrumented against
it and no telemetry SDK is installed.

Provisioning: [AZURE_SETUP.md](AZURE_SETUP.md).

## 5. Authentication

Two methods, one interface. `MockIdentityProvider` mints HS256 tokens for four seeded personas
(8-hour TTL) for local development and demos; `EntraIdentityProvider` validates RS256 tokens
against the tenant JWKS, checking issuer, audience and expiry. Both return the same `UserContext`
(`user_id`, `email`, `groups`), so nothing downstream depends on which was used.

On the client, `NEXT_PUBLIC_AUTH_MODE` (`mock` | `entra` | `hybrid`, default `hybrid`) decides
which login sections render. Microsoft sign-in stores the **ID token**, not the access token,
because the backend validates `audience = AZURE_CLIENT_ID` and only the ID token carries that
audience.

Detail: [AUTHENTICATION.md](AUTHENTICATION.md).

## 6. Storage

Three distinct stores, each with a clear job:

- **Blob / filesystem** — the original bytes. Referenced by `Document.storage_uri` and re-read on
  reindex. Never read during retrieval.
- **Vector store** — chunk text, embedding and `acl_tags`. The only store queried at retrieval
  time.
- **Metadata store** — document records, chat sessions and messages, audit entries.

Deleting a document removes all three, in that order: vectors, then blob, then metadata. Vectors
go first so a partial failure cannot leave orphaned chunks retrievable after their metadata is
gone.

Detail: [DATABASE_DESIGN.md](DATABASE_DESIGN.md).

## 7. Search

Query → embed → build `SecurityFilter` from the caller's groups → vector search with that filter
enforced inside the adapter (a true pre-filter on Azure AI Search; an over-fetch plus post-filter on
Chroma) → drop results below `RETRIEVAL_NO_MATCH_THRESHOLD` → ranked `SearchResult`s.

`groups` is a required argument on `SearchService.search()` and on
`VectorSearchService.search()`. There is no overload that omits it, which is what makes "we forgot
to apply the filter" unrepresentable rather than merely unlikely.

Detail: [SEARCH_PIPELINE.md](SEARCH_PIPELINE.md).

## 8. LLM usage

The model is called in at most two places per chat turn:

1. **Query rewriting** — only when history exists. Best-effort: any failure falls back to the
   original message.
2. **Answer generation** — only when retrieval returned at least one chunk. If it returned none,
   the model is never called and the fixed no-answer sentence is returned.

The system prompt instructs the model to answer only from the numbered excerpts, to cite every
claim with the matching `[n]`, and to reply with an exact sentence when the answer is not present.

## 9. Chat

Sessions are server-side (`chat_sessions`, `chat_messages`), scoped by `user_id`. A session is
created on its first turn and titled from the opening message (truncated to 60 characters).
History is capped by `HISTORY_MAX_TURNS`, then trimmed oldest-first to `HISTORY_TOKEN_BUDGET`
using tiktoken.

The response is `text/event-stream` with two event types: `token` (the answer in 40-character
slices) and a terminal `citations` event carrying the citation list and the session ID. The answer
is fully generated before the stream begins — the SSE frames replay a finished string. That is a
deliberate trade for citation correctness, explained in [CHAT_PIPELINE.md](CHAT_PIPELINE.md) §6.

## 10. Document pipeline

Upload → validate → store bytes → persist metadata → parse → chunk → embed → index → status
`indexed`. The whole pipeline runs synchronously inside the request, so the HTTP response reflects
the true outcome. Failures mark the document `failed` with a human-readable reason that the UI
surfaces.

Detail: [DOCUMENT_PIPELINE.md](DOCUMENT_PIPELINE.md).

## 11. Security

- Authentication on every route except `/health` and `/auth/dev-login`.
- Retrieval is security-trimmed inside the vector store, before ranking.
- Every search and chat turn is audit-logged with user, query, rewritten query, retrieved chunk
  IDs, answer snippet and latency.
- Secrets live in `.env` (gitignored) or Key Vault; only variable names appear in the repository.

**Known gap:** the document endpoints and the audit-log endpoint check authentication but not
group membership, and the admin restriction on Dashboard, Documents and Audit Log is enforced in
the UI only. [SECURITY.md](SECURITY.md) §7 covers the exposure and the fix.

## 12. Error handling

Every failure produces the same envelope, with a `request_id` that also appears in the response
headers and the structured logs.

| Condition | Status | `error` |
| --- | --- | --- |
| Unknown document or conversation | 404 | `DocumentNotFoundError` / `ConversationNotFoundError` |
| Provider call failed (embedding, LLM, search, storage, parsing) | 502 | Concrete provider error class |
| Container not built / provider unavailable | 503 | `ProviderUnavailableError` |
| Missing or invalid token | 401 | `Unauthorized` |
| Request body or params invalid | 422 | `ValidationError` |
| Upload too large | 413 | `PayloadTooLarge` |
| Anything unhandled | 500 | `InternalServerError` |

Unhandled exceptions log a full traceback server-side and return a generic message to the client —
internal detail is never leaked.

## 13. Design decisions and their trade-offs

| Decision | Gained | Given up |
| --- | --- | --- |
| Provider pattern with dual adapter sets | Offline development; incremental cloud adoption; testable domain | More indirection; two implementations to maintain per capability |
| Local-first defaults | No cloud account needed to run or develop | Local quality (`qwen2.5:3b`) is below Azure OpenAI |
| All logic in FastAPI, Next.js as proxy | One authorization path; replaceable frontend | One extra network hop |
| Synchronous ingestion | Response reflects the true outcome | Large documents hold a request open |
| Generate fully, then replay over SSE | Citations validated against the final answer | No genuine first-token latency benefit |
| Client-side conversation management | Rename/pin/delete shipped without backend changes | Per-browser only; not portable between devices |
| Threshold-based no-match | No special-casing; model never called without context | Threshold needs retuning per vector store |

## 14. What is not in the system

Stated explicitly so nobody looks for them: no infrastructure-as-code (`infra/` is empty), no
Dockerfile or compose file, no CI pipeline, no deployed environment, no OpenAI chat adapter, no
telemetry instrumentation, no rate limiting, no server-side conversation deletion or rename, and no
document-level ACL enforcement on the metadata endpoints.
