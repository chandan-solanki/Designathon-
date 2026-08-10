# Backend Guide

Working in the FastAPI service. [ARCHITECTURE.md](ARCHITECTURE.md) explains *why* it is shaped
this way; this document covers *how to work in it*.

---

## 1. Layout

```
backend/
├── pyproject.toml           dependencies + ruff/mypy/pytest config
├── uv.lock                  pinned resolution (committed)
├── .python-version          3.11
├── .env.example             every variable, annotated
└── app/
    ├── main.py              create_app(): container, handlers, middleware, routers
    ├── api/
    │   ├── deps.py          DI: get_container + service factories
    │   ├── error_handlers.py exception → status → JSON envelope
    │   └── v1/              health, auth, documents, admin, search, chat
    ├── core/
    │   ├── config.py        Settings + get_settings()
    │   ├── container.py     ProviderContainer + build_container()
    │   ├── security.py      get_current_user()
    │   ├── middleware.py    RequestContextMiddleware
    │   ├── logging.py       JSON formatter
    │   └── keyvault.py      optional Key Vault → environment
    ├── domain/
    │   ├── models/          pydantic models (logical schema)
    │   ├── interfaces/      nine ABCs (the ports)
    │   ├── services/        Ingestion, Search, Chat + pure collaborators
    │   └── exceptions.py    RAGError hierarchy
    └── providers/
        ├── local/           filesystem, pypdf, Ollama, OpenAI, Chroma, SQLite, mock identity
        └── azure/           Blob, Document Intelligence, Azure OpenAI, AI Search, Cosmos, Entra
```

## 2. Running it

```bash
cd backend
uv sync                                             # install from uv.lock
cp .env.example .env                                # defaults are the fully local stack
uv run uvicorn app.main:app --reload --port 8000
```

`uv run` is the canonical invocation — it resolves the project environment without requiring an
activated virtualenv. Set `DEV_JWT_SECRET` to any non-empty value or the container will refuse to
build the mock identity provider.

Quality gates:

```bash
uv run ruff check .        # lint (E, F, I, UP, B, ASYNC; line length 100)
uv run ruff format .
uv run mypy app            # strict = true
uv run pytest              # see TESTING.md
```

## 3. Application startup

```python
def create_app() -> FastAPI:
    app = FastAPI(title="Enterprise RAG Knowledge Assistant API", lifespan=_lifespan)

    settings = get_settings()
    app.state.settings = settings

    try:
        app.state.container = build_container(settings)
        app.state.provider_error = None
    except (NotImplementedError, ConfigurationError) as exc:
        app.state.container = None
        app.state.provider_error = str(exc)
        logger.warning("Provider wiring incomplete or misconfigured: %s", exc, ...)

    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)

    for router in (health, auth, documents, admin, search, chat):
        app.include_router(router.router, prefix="/api/v1")
    return app
```

The `try/except` is the important part: **a misconfigured app still starts.** It reports the reason
from `GET /api/v1/health` and returns 503 from provider-backed routes, which is far easier to
diagnose than a container that exits on boot.

`configure_logging()` runs at import time, before anything can emit a log line.

## 4. Configuration

`Settings` (pydantic-settings) reads `.env` and the environment. Every field has a default, and
**`Settings()` never fails to construct** — deliberately, so the app can boot and self-report.

Provider switches use `Literal` types, so an invalid value fails validation at startup rather than
surfacing as an `AttributeError` deep in the container:

```python
provider_storage: Literal["local", "azure"] = "local"
provider_embedding: Literal["openai", "ollama", "azure"] = "openai"
provider_metadata_db: Literal["sqlite", "cosmos"] = "sqlite"
provider_identity: Literal["mock", "entra"] = "mock"
```

Field names map to env vars by upper-casing: `azure_search_endpoint` ← `AZURE_SEARCH_ENDPOINT`.

`get_settings()` is `@lru_cache`d and calls `load_secrets_into_env()` first, so a secret pulled
from Key Vault is visible to the fields exactly as if it had been in `.env`.

> `env_file=".env"` is hardcoded, which means **pytest also reads the real `backend/.env`**. That is
> the cause of the ten `test_container.py` failures on a machine with a populated `.env` — see
> [TESTING.md](TESTING.md) §5.

## 5. Dependency injection

`app/api/deps.py` is the only place services are constructed.

```python
def get_container(request: Request) -> ProviderContainer:
    container = request.app.state.container
    if container is None:
        raise ProviderUnavailableError(request.app.state.provider_error)
    return container

@lru_cache
def _chunking_service() -> ChunkingService:
    return ChunkingService()          # builds a tiktoken encoding — share one instance

def get_chat_service(container: Annotated[ProviderContainer, Depends(get_container)]) -> ChatService:
    settings = get_settings()
    return ChatService(
        search=get_search_service(container), llm=container.llm,
        chat_history=container.chat_history, audit_log=container.audit_log,
        prompt_builder=_prompt_builder(),
        history_max_turns=settings.history_max_turns,
        history_token_budget=settings.history_token_budget,
    )
```

Routers depend on these, never on concrete providers:

```python
@router.post("", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    search_service: Annotated[SearchService, Depends(get_search_service)],
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> SearchResponse:
```

## 6. Writing a router

Conventions to follow:

```python
router = APIRouter(prefix="/documents", tags=["documents"])

@router.get("/{document_id}", response_model=Document)
async def get_document(
    document_id: str,
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> Document:
    return await container.doc_metadata.get(document_id)
```

- **Always declare `response_model`** (except for `StreamingResponse`) — it is the contract and the
  OpenAPI schema.
- **Always depend on `get_current_user`** unless the endpoint is genuinely public.
- **Do not catch domain exceptions to convert them.** `doc_metadata.get()` raising
  `DocumentNotFoundError` already becomes a 404 with a consistent envelope. A local `try/except`
  duplicates the mapping and eventually diverges from it.
- **Use `HTTPException` only for conditions with no domain exception** — request-shaped validation
  such as an unsupported file extension.
- **Async all the way down.** Every provider call is awaitable; a blocking call in a handler stalls
  the event loop.

## 7. Repositories

Three interfaces, each with a SQLite and a Cosmos implementation. Contracts both sides honour:

- `get()` raises `DocumentNotFoundError` for an unknown ID.
- `delete()` is a no-op for an unknown ID (so retries are safe).
- `ensure_session()` is idempotent and only applies `title` at creation.
- `list()` returns newest-first where ordering is meaningful.

A SQLite adapter maps ORM rows to domain models:

```python
async def get(self, document_id: str) -> Document:
    async with self._sessionmaker() as session:
        row = await session.get(DocumentORM, document_id)
        if row is None:
            raise DocumentNotFoundError(document_id)
        return _to_domain(row)
```

A Cosmos adapter maps dicts, translating `CosmosResourceNotFoundError` the same way. Keep the two
behaviourally identical — tests assert against the interface, not the implementation.

## 8. Writing a provider

To add an adapter (say, an S3 storage provider):

1. **Implement the interface** in `app/providers/<group>/`:

```python
class S3StorageService(StorageService):
    async def upload(self, content: bytes, path: str) -> str: ...
    async def download(self, uri: str) -> bytes: ...
    async def delete(self, uri: str) -> None: ...
```

2. **Define an error type** subclassing the matching domain exception, so the centralized handler
   maps it with no extra wiring:

```python
class S3StorageServiceError(StorageProviderError):
    """Raised when S3 can't be reached or returns an unusable result."""
```

3. **Wrap SDK failures** at the boundary — SDK exception types must not escape the adapter.

4. **Add settings** to `Settings` and `.env.example`.

5. **Add a branch** to the matching `_build_*` in `container.py`, raising `ConfigurationError` with
   an actionable message when required settings are blank:

```python
if not settings.s3_bucket:
    raise ConfigurationError(
        "S3_BUCKET must be set when PROVIDER_STORAGE=s3 (see backend/.env.example)."
    )
```

6. **Widen the `Literal`** on the switch field.

7. **Write unit tests** against a fake SDK client — see `test_azure_blob_storage.py` for the
   pattern. No network in unit tests.

Nothing in `app/domain` changes.

## 9. Domain services

Rules that keep the layer testable:

- **Constructor-inject every dependency.** No module-level singletons, no imports of concrete
  providers.
- **Import only the standard library plus the allowlist** (`pydantic`, `tiktoken`). Enforced by
  `test_domain_import_boundary.py` — extend `ALLOWED_THIRD_PARTY` there only for a genuinely
  provider-independent concern, never for an SDK.
- **Raise domain exceptions**, never `HTTPException`.
- **Log with structured `extra`**, not string interpolation:

```python
logger.info("Document indexed", extra={"document_id": document_id, "chunk_count": len(chunks)})
```

## 10. Error handling

Four handlers, one envelope. To add a mapping, add the exception to `_STATUS_BY_EXCEPTION`:

```python
_STATUS_BY_EXCEPTION: dict[type[RAGError], int] = {
    DocumentNotFoundError: status.HTTP_404_NOT_FOUND,
    EmbeddingProviderError: status.HTTP_502_BAD_GATEWAY,
    ProviderUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
    ...
}
```

Lookup is `isinstance`-based over insertion order, so a provider-specific subclass inherits its
parent's status automatically.

> **Do not reuse another response's headers when constructing an error response.** A previous bug
> copied FastAPI's default handler's headers — including its `content-length`, computed for a
> smaller body — onto a larger envelope. The mismatch corrupted HTTP framing and made every 401
> hang behind the Next.js proxy. `test_error_handlers.py` now asserts declared `content-length`
> matches the real body for every handler.

## 11. Middleware

`RequestContextMiddleware` is raw ASGI, not `BaseHTTPMiddleware`, **specifically so SSE is not
buffered** — `BaseHTTPMiddleware` collects the response body, which would break streaming.

It reads or mints `x-request-id`, exposes it on `request.state`, appends it to response headers,
and logs one structured line per request. Any new middleware on this app should follow the same
approach for the same reason.

## 12. Logging

JSON output, configured at import:

```json
{"timestamp":"2026-08-06T17:51:21Z","level":"INFO","logger":"app.request",
 "message":"request completed","request_id":"0c2a…","user_id":"hr@example.com",
 "method":"POST","path":"/api/v1/chat","status_code":200,"latency_ms":842.11}
```

Levels: `INFO` for normal operations, `WARNING` for handled degradations (a failed query rewrite,
a 4xx), `ERROR` with `exc_info` for 5xx and pipeline failures.

## 13. Common tasks

**Add an endpoint** — add the handler to the appropriate `v1/*.py`, define request/response models
in that file, declare `response_model`, add the auth dependency, then write an integration test in
`tests/integration/`.

**Add a setting** — add the field to `Settings` (with a default), document it in `.env.example`
with a comment explaining when it applies, and read it where it is used (usually `deps.py` or
`container.py`).

**Change chunking** — edit the constants in `chunking_service.py`. Any change invalidates the
index; every document must be reindexed.

**Change the prompt** — edit `_SYSTEM_INSTRUCTIONS` in `prompt_builder.py`. `test_prompt_builder.py`
asserts the grounding rules are present; update the tests deliberately, not reflexively.

**Switch to Azure** — set the `PROVIDER_*` switches and the matching `AZURE_*` values, then check
`GET /api/v1/health` reports `providers_configured: true`. See [AZURE_SETUP.md](AZURE_SETUP.md).

## 14. Gotchas

- **`.env` leaks into tests.** `env_file=".env"` is hardcoded on `Settings`. See
  [TESTING.md](TESTING.md) §5.
- **`PROVIDER_LLM=openai` is not implemented** — it resolves to `UnimplementedLLMService`, which
  raises. Use `ollama` or `azure`.
- **Embedding dimensions must match the vector index.** Azure AI Search is provisioned at 1536
  (matching `text-embedding-3-small`); `nomic-embed-text` produces 768 and will fail to index.
- **Deleting Cosmos containers or the Search index out from under a running app** breaks it until
  restart, because both cache their handles after first use.
- **`build_container()` must stay safe to call with a running event loop.** That is why SQLite DDL
  uses the sync driver.
- **Never construct an `HTTPException` for a condition with a domain exception.**
