# Architecture

How the backend is structured, why, and where every major piece lives.

> This document describes the **implemented** system. An earlier version of this file described a
> pre-implementation plan (RAG logic living in Next.js Route Handlers, Azure-first from day one)
> that the build deliberately inverted. That original plan is preserved at
> `so-i-want-to-ticklish-bunny.md` in the repository root; see [ROADMAP.md](ROADMAP.md) §1 for why
> the design changed.

![Architecture](diagrams/architecture.png)
*Source: [`diagrams/architecture.drawio`](diagrams/architecture.drawio)*

---

## 1. The organizing idea

The project has one architectural commitment: **the domain layer must not know what
infrastructure it is running on.** Everything else follows from that.

Concretely, `IngestionService`, `SearchService` and `ChatService` never mention Ollama, OpenAI,
Azure, Chroma, SQLite or Cosmos. They depend on nine abstract interfaces. Two complete sets of
adapters implement those interfaces — one local, one Azure — and a composition root picks one
adapter per interface at startup based on environment variables.

The payoff is concrete rather than theoretical:

- The entire system runs offline on a laptop with no cloud account, which is how it was developed.
- Moving onto Azure is an `.env` change, not a rewrite — and it can be done one capability at a
  time (Azure OpenAI for embeddings while still using local Chroma, for example).
- The domain layer is unit-testable without mocking an SDK, because the seams are ordinary Python
  abstract base classes.

A unit test (`tests/unit/test_domain_import_boundary.py`) asserts that `app/domain` imports nothing
outside the standard library except an explicit allowlist — `pydantic` and `tiktoken` — so the
boundary cannot erode silently. (tiktoken is allowed because token counting is a domain rule:
`ChunkingService` sizes chunks and `ChatService` trims history by tokens, and neither varies by
provider.)

## 2. Layers

```
app/api/       ← HTTP concerns only: routing, auth dependency, error mapping, middleware
app/domain/    ← Business rules. Models, interfaces (ports), services. No SDK imports.
app/providers/ ← Adapters. local/ and azure/ implementations of the ports.
app/core/      ← Composition root and cross-cutting: settings, container, security, logging.
```

Dependency direction is inward: `api → domain`, `providers → domain`, `core → providers + domain`.
Nothing in `domain` imports from `api`, `providers` or `core`.

### API layer — `app/api/`

| File | Responsibility |
| --- | --- |
| `v1/health.py` | Liveness plus provider-wiring status |
| `v1/auth.py` | Developer login |
| `v1/documents.py` | Upload, list, get, delete, reindex |
| `v1/admin.py` | Audit log listing |
| `v1/search.py` | Retrieval-only search |
| `v1/chat.py` | Chat turn and SSE response, session and message listing |
| `deps.py` | FastAPI dependency providers that assemble domain services |
| `error_handlers.py` | Exception → HTTP status → JSON envelope |

Routers translate HTTP to domain calls and back. They do not implement business rules. Where a
condition has a domain exception (a missing document, an unowned conversation), the router raises
the domain exception and lets `error_handlers.py` map it, rather than constructing an
`HTTPException` locally — so the mapping lives in one place.

### Domain layer — `app/domain/`

**Models** (`models/`) are pydantic classes describing the logical schema: `Document`,
`DocumentStatus`, `ParsedDocument`/`ParsedTextBlock`, `Chunk`/`EmbeddedChunk`, `SearchResult`,
`SecurityFilter`, `Citation`, `ChatSession`, `ChatMessage`, `ChatAnswer`, `Message`,
`MessageRole`, `AuditEntry`, `UserContext`, `MockUser`.

**Interfaces** (`interfaces/`) are the ports — see §4.

**Services** (`services/`) hold the business rules — see §5.

**Exceptions** (`exceptions.py`) are a plain `Exception` hierarchy with no framework dependency,
which is what lets domain code and providers raise them without breaking the import boundary.

```
RAGError
├── NotFoundError
│   ├── DocumentNotFoundError
│   └── ConversationNotFoundError
├── UnauthorizedDocumentAccessError      (defined; not raised anywhere — see SECURITY.md)
├── ProviderError
│   ├── EmbeddingProviderError
│   ├── VectorSearchError
│   ├── StorageProviderError
│   ├── DocumentIntelligenceError
│   ├── LLMGenerationError
│   └── ProviderUnavailableError
└── ConfigurationError
```

Provider-specific errors subclass the matching domain type — `AzureAISearchServiceError` extends
`VectorSearchError`, `OllamaLLMServiceError` extends `LLMGenerationError` — so a new provider is
mapped to the right HTTP status automatically, with no change to `error_handlers.py`.

### Providers — `app/providers/`

`local/` and `azure/` each contain one adapter per port. Adapters are the only place SDK types
appear. Each translates provider-native failures into the matching domain exception.

### Core — `app/core/`

| File | Responsibility |
| --- | --- |
| `config.py` | `Settings` (pydantic-settings) and the cached `get_settings()` |
| `container.py` | `ProviderContainer` and `build_container()` — the composition root |
| `security.py` | `get_current_user()` — bearer token to `UserContext` |
| `middleware.py` | `RequestContextMiddleware` — request ID and access log |
| `logging.py` | JSON log formatter and `configure_logging()` |
| `keyvault.py` | Optional Key Vault → process environment secret loading |

## 3. Dependency injection

Two levels, deliberately separated.

**Level 1 — infrastructure selection, once per process.** `build_container(settings)` reads the
`PROVIDER_*` switches and returns a `ProviderContainer` dataclass holding one instance per port.
It is called from `create_app()` and stored on `app.state.container`.

```python
@dataclass
class ProviderContainer:
    storage: StorageService
    parser: DocumentParserService
    embedding: EmbeddingService
    vector_search: VectorSearchService
    llm: LLMService
    identity: IdentityProvider
    chat_history: ChatHistoryRepository
    doc_metadata: DocumentMetadataRepository
    audit_log: AuditLogRepository
```

If a provider cannot be built — an Azure switch with blank settings — `_build_*` raises
`ConfigurationError`. `create_app()` catches it, leaves `app.state.container` as `None`, and
records the message in `app.state.provider_error`. **The process still starts.** `GET /health`
reports `providers_configured: false` with the reason, and every provider-backed route returns
`503 ProviderUnavailableError` from `get_container()`. Misconfiguration is therefore diagnosable
from outside the container rather than appearing as a crash loop.

**Level 2 — per-request service assembly.** `app/api/deps.py` composes domain services from the
container:

```python
def get_search_service(container: Annotated[ProviderContainer, Depends(get_container)]) -> SearchService:
    settings = get_settings()
    return SearchService(
        embedding=container.embedding,
        vector_search=container.vector_search,
        default_top_k=settings.retrieval_top_k,
        no_match_threshold=settings.retrieval_no_match_threshold,
    )
```

Stateless pure collaborators (`ChunkingService`, `PromptBuilder`) are `@lru_cache`d so one shared
instance is reused. It matters most for `ChunkingService`, which builds a tiktoken encoding in its
constructor; `PromptBuilder` is genuinely free to construct and is cached for consistency.

Because everything is constructor-injected, tests override exactly one thing:

```python
app.dependency_overrides[get_container] = lambda: test_container
```

## 4. The provider pattern

![Provider abstraction](diagrams/provider-abstraction.png)
*Source: [`diagrams/provider-abstraction.drawio`](diagrams/provider-abstraction.drawio)*

| Port | Switch | Local adapter | Azure adapter |
| --- | --- | --- | --- |
| `StorageService` | `PROVIDER_STORAGE` | `LocalFilesystemStorageService` | `AzureBlobStorageService` |
| `DocumentParserService` | `PROVIDER_DOCUMENT_PARSER` | `LocalPdfParserService` | `AzureDocumentIntelligenceService` |
| `EmbeddingService` | `PROVIDER_EMBEDDING` | `OpenAIEmbeddingService` / `OllamaEmbeddingService` | `AzureOpenAIEmbeddingService` |
| `VectorSearchService` | `PROVIDER_VECTOR_SEARCH` | `ChromaVectorSearchService` | `AzureAISearchService` |
| `LLMService` | `PROVIDER_LLM` | `OllamaLLMService` (`openai` → `UnimplementedLLMService`) | `AzureOpenAILLMService` |
| `IdentityProvider` | `PROVIDER_IDENTITY` | `MockIdentityProvider` | `EntraIdentityProvider` |
| `ChatHistoryRepository` | `PROVIDER_METADATA_DB` | `SqliteChatHistoryRepository` | `CosmosChatHistoryRepository` |
| `DocumentMetadataRepository` | `PROVIDER_METADATA_DB` | `SqliteDocumentMetadataRepository` | `CosmosDocumentRepository` |
| `AuditLogRepository` | `PROVIDER_METADATA_DB` | `SqliteAuditLogRepository` | `CosmosAuditLogRepository` |

Notes on the edges of the table:

- The three repositories move together under one switch. They share a connection (one
  `async_sessionmaker` for SQLite, one `CosmosClient` for Cosmos), so splitting them would mean
  managing several connections to the same store for no benefit.
- `PROVIDER_LLM=openai` resolves to `UnimplementedLLMService`, which raises `NotImplementedError`.
  The switch value is reserved; the adapter was never written because the development environment
  is deliberately offline. This is a real gap, documented rather than hidden.
- `PROVIDER_EMBEDDING=openai` **is** implemented — embeddings and chat completions are separate
  ports, and only the chat one lacks an OpenAI adapter.

### Interface definitions

```python
class StorageService(ABC):
    async def upload(self, content: bytes, path: str) -> str: ...   # returns a URI
    async def download(self, uri: str) -> bytes: ...
    async def delete(self, uri: str) -> None: ...

class DocumentParserService(ABC):
    async def parse(self, content: bytes, filename: str) -> ParsedDocument: ...

class EmbeddingService(ABC):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...

class VectorSearchService(ABC):
    async def index(self, chunks: list[EmbeddedChunk]) -> None: ...
    async def search(self, query_embedding: list[float], acl_filter: SecurityFilter,
                     top_k: int) -> list[SearchResult]: ...
    async def delete_by_document(self, document_id: str) -> None: ...

class LLMService(ABC):
    async def complete(self, messages: list[Message]) -> str: ...
    def stream_complete(self, messages: list[Message]) -> AsyncIterator[str]: ...

class IdentityProvider(ABC):
    async def validate_token(self, token: str) -> UserContext: ...
    async def dev_login(self, user_id: str) -> str: ...
```

Plus three repositories: `ChatHistoryRepository` (`get_recent`, `save`, `list_sessions`,
`ensure_session`), `DocumentMetadataRepository` (`save`, `get`, `list`, `update_status`,
`delete`) and `AuditLogRepository` (`append`, `list`).

Two design points worth calling out:

- **`VectorSearchService.search()` takes the ACL filter as a required parameter.** It is not
  optional and there is no unfiltered overload. Security trimming cannot be skipped by accident
  because there is no signature that allows it.
- **`LLMService.stream_complete()` exists but the chat path does not use it.** `ChatService`
  calls `complete()` and returns a finished answer; the SSE endpoint replays that string in
  40-character slices. The reason is citation correctness — see
  [CHAT_PIPELINE.md](CHAT_PIPELINE.md) §6.

## 5. The services

### `IngestionService`

Owns the document pipeline: store the bytes, persist metadata, then parse → chunk → embed →
index, advancing `DocumentStatus` at each step. Runs synchronously inside the request, so the
status returned to the caller is the real outcome rather than "accepted". Any pipeline exception
marks the document `failed` with the exception message and re-raises. Two conditions are treated
as expected failures rather than errors — no extractable text (a scan needing OCR) and zero chunks
produced — and both set `failed` with a specific message and return without raising.

`reindex()` re-runs the same pipeline from the already-stored bytes, purging the document's
existing vectors first so a reindex cannot leave stale chunks behind if section boundaries shifted.

Full detail: [DOCUMENT_PIPELINE.md](DOCUMENT_PIPELINE.md).

### `SearchService`

Embeds the query, converts the caller's groups into a `SecurityFilter`, asks the vector store for
`top_k` candidates, and drops anything scoring below `RETRIEVAL_NO_MATCH_THRESHOLD`. `groups` is a
required argument. Threshold filtering is what makes "no relevant content" an ordinary empty list
rather than a special case.

Full detail: [SEARCH_PIPELINE.md](SEARCH_PIPELINE.md).

### `ChatService`

Orchestrates a full turn: ensure the session exists, load and trim history, rewrite the message
into a standalone query when there is history, retrieve, build the prompt, call the model, derive
citations, persist both turns, and append an audit entry. Two rules matter:

- **Only retrieval sees the rewritten query.** History, the answer prompt, the persisted
  transcript and the session title all keep the user's original words.
- **When retrieval returns nothing, the model is never called.** The answer is the fixed
  `NO_ANSWER_RESPONSE` constant, and citations are empty. There is nothing a model could add, and
  calling it would only create hallucination risk.

Query rewriting is best-effort: any failure, or a blank result, falls back to the original message
rather than failing the turn.

Full detail: [CHAT_PIPELINE.md](CHAT_PIPELINE.md).

### Pure collaborators

These are concrete classes, not ports, because their behaviour does not vary by infrastructure.

- **`ChunkingService`** — groups parsed blocks into sections by heading, then slides a 650-token
  window with 100-token overlap within each section. A section under 800 tokens is emitted whole.
  Chunks never span a heading boundary.
- **`PromptBuilder`** — assembles the system message (grounding rules plus numbered context),
  history turns, and the question. Also builds the separate query-rewrite prompt. Stateless and
  fully unit-testable.
- **`citation_builder.build_citations()`** — maps retrieved chunks to footer citations, but
  **only for numbers the answer actually cites**. Retrieving a chunk is not evidence the model
  used it; showing it as a source would misrepresent the answer's grounding.
- **`security_filter_builder.build_filter()`** — the single function turning group membership into
  a `SecurityFilter`. One definition of ACL semantics, shared by every vector store adapter.

## 6. Repository pattern

The three repositories abstract persistence. `domain/models/` is the logical schema; each adapter
owns its physical shape and translates.

- SQLite adapters map to SQLAlchemy ORM classes in `providers/local/sqlite_models.py`.
- Cosmos adapters map to plain dicts through `_to_item()` / `_to_domain()` functions, with
  datetimes serialized as ISO-8601 strings.

Both sides honour the same contracts, notably: `get()` raises `DocumentNotFoundError` for an
unknown ID, and `delete()` is a no-op for one. Cosmos containers are created on first use
(`LazyCosmosContainer`), so a freshly provisioned, empty account works with no manual setup.

See [DATABASE_DESIGN.md](DATABASE_DESIGN.md).

## 7. Cross-cutting concerns

**Request context.** `RequestContextMiddleware` is raw ASGI rather than `BaseHTTPMiddleware` —
specifically so it does not buffer the SSE response. It accepts an inbound `X-Request-ID` or mints
a UUID, exposes it as `request.state.request_id`, appends it to the response headers, and emits
one structured access-log line per request with method, path, status, latency and user ID.

**Error handling.** Four handlers cover every failure mode and produce one envelope shape:

```json
{ "error": "DocumentNotFoundError", "message": "Document not found: abc",
  "detail": "Document not found: abc", "request_id": "..." }
```

`detail` is retained because the frontend already reads it; `error`, `message` and `request_id`
are additive. A support conversation can therefore start from the request ID shown in the UI and
find the exact log line.

**Logging.** `configure_logging()` installs a JSON formatter at import time. Services log
structured `extra` fields (`document_id`, `session_id`, `chunk_count`, `latency_ms`) rather than
interpolating them into messages.

**Configuration.** `Settings` never fails to construct, even with a wholly incomplete `.env` —
that is deliberate, so the app can boot and report its own status. Validation of "is this switch
actually usable" lives in `container.py`, which produces a specific, actionable message naming the
exact variables required.

## 8. Frontend architecture

The frontend is intentionally thin. It holds no RAG logic, calls no Azure SDK other than MSAL, and
holds no secrets. Its entire server-side surface is one rewrite rule:

```ts
async rewrites() {
  return [{ source: "/api/:path*", destination: `${BACKEND_API_URL}/api/:path*` }];
}
```

Consequences worth understanding:

- The browser is always same-origin with the API, so **the backend ships no CORS middleware** —
  there is no cross-origin request to permit.
- Authorization exists in exactly one place. There is no second, JavaScript-side implementation of
  security trimming to keep in sync.
- `BACKEND_API_URL` is read inside `rewrites()`, which Next.js evaluates at **build** time for a
  production build. Changing it requires a rebuild, not just a restart.

Some product features are client-only because the backend has no endpoint for them: conversation
rename/pin/delete/duplicate, search history, UI preferences, and uploaded-file sizes all live in
`localStorage`. [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md) §7 lists each one and its key, and the UI
discloses the limitation where a user could otherwise be misled (deleting a conversation says it
is removed "from your conversation list on this device").

## 9. Known architectural gaps

Documented here rather than in a footnote, because a team taking this over needs them up front.

1. **Authorization is enforced at retrieval, not at the resource endpoints.** `GET /documents`,
   `GET /documents/{id}`, `DELETE /documents/{id}`, `POST /documents/{id}/reindex` and
   `GET /admin/audit-log` require a valid token but do not check group membership.
   `UnauthorizedDocumentAccessError` exists and is mapped to 403, but nothing raises it. The
   "admin-only" restriction on Dashboard, Documents and Audit Log is a **UI gate only**. See
   [SECURITY.md](SECURITY.md) §7.
2. **`PROVIDER_LLM=openai` is not implemented** and resolves to a service that raises.
3. **Application Insights is configuration only.** The connection string is accepted; nothing is
   instrumented against it, and no telemetry SDK is installed.
4. **No infrastructure-as-code.** `infra/` and `scripts/` contain only `.gitkeep`.
