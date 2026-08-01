# Enterprise RAG Knowledge Assistant — Implementation Roadmap

## Context

`docs/ARCHITECTURE.md` (and its condensed twin `.claude/CLAUDE.md`) describe a hackathon build that goes **straight to Azure**: Next.js Route Handlers call Azure OpenAI/Azure AI Search/Entra ID directly, FastAPI only handles `/ingest` + `/admin`, and no local-dev story exists. We do not have Azure resources yet, and the new requirement is that the **entire app be built and demoable locally first**, with every external dependency (storage, vector search, embeddings, generation, document parsing, identity, database) sitting behind an interface so Azure can be swapped in later by changing configuration, not code.

That requirement directly conflicts with one decision in `docs/ARCHITECTURE.md`: Next.js calling Azure SDKs directly for `/chat` is itself "business logic calling a cloud SDK directly," which the new provider-abstraction rule forbids. Four resulting fork points were resolved with the user before writing this roadmap:

| Decision | Chosen |
|---|---|
| Where does chat/retrieval business logic live? | **Consolidated into FastAPI.** Next.js keeps a `/api/chat` route for topology/demo parity with the original doc, but it is a thin authenticated proxy (session cookie → forwards to FastAPI, streams the SSE response back) with zero business logic and zero SDK calls. All retrieval, prompt orchestration, generation, and citation logic lives in one Python provider/DI system. |
| What powers local LLM + embeddings? | **Real OpenAI API (non-Azure).** Same `openai` SDK and wire format Azure OpenAI uses, just pointed at `api.openai.com`. Minimizes the diff between `OpenAILLMService`/`OpenAIEmbeddingService` and their `AzureOpenAI*` counterparts, and gives real answer/citation quality to validate before Azure exists. |
| What backs local metadata/chat-history/audit repositories? | **SQLite** (via SQLAlchemy async + `aiosqlite`), zero infra to run. |
| How is identity/group-membership simulated locally, to keep security trimming mandatory from day one? | **Mock identity provider with a dev-login step** — picks from preset test users with different group memberships, issues a locally-signed JWT carrying a `groups` claim, so the security-trimming filter path is exercised for real from the first retrieval test onward. |

Everything below builds on top of these four decisions plus everything already fixed in `docs/ARCHITECTURE.md` (chunking size, citation format, grounding rule, conventions, Day-1–4 intent). Nothing in `docs/ARCHITECTURE.md` is discarded — it's the *target end state*; this roadmap is the *path to it that happens to visit "local" before "Azure."*

**Notable gap found during exploration:** `sample_docs/` is referenced in all three existing docs as an existing placeholder folder but does not currently exist in the repo. It's created in Sprint 1.

---

## Architecture Overview

```
                         ┌─────────────────────────────┐
                         │   Next.js 15 (frontend/)     │
                         │  - Chat UI, Admin UI          │
                         │  - /api/auth  (thin proxy)     │
                         │  - /api/chat  (thin SSE proxy)  │
                         │  NO business logic, NO SDKs     │
                         └───────────────┬─────────────────┘
                                         │ HTTPS (JSON / SSE)
                         ┌───────────────▼─────────────────┐
                         │      FastAPI (backend/)           │
                         │  api/  → routers (HTTP only)       │
                         │  domain/services/ → orchestration   │
                         │      (depends ONLY on interfaces)    │
                         │  domain/interfaces/ → ABCs             │
                         │  providers/local/  ─┐                  │
                         │  providers/azure/   ─┼─ implement ABCs   │
                         └───────────────────────┴──────────────────┘
                                    │ chosen at runtime via
                                    │ Settings.PROVIDER_* + ProviderContainer
                    ┌───────────────┼────────────────────────────────┐
                    ▼               ▼                ▼                ▼
          Local: Chroma      Local: filesystem   Local: SQLite   Local: OpenAI API
          Azure: AI Search   Azure: Blob Storage Azure: Cosmos DB Azure: Azure OpenAI
                                                                  Azure: Doc Intelligence
                                                                  Azure: Entra ID
```

**Rule enforced throughout:** nothing under `domain/` (models, interfaces, services) imports `openai`, `azure-*`, `chromadb`, or any SDK. Only files under `providers/local/` and `providers/azure/` import SDKs. Routers only import `domain/services` and `core/di`.

---

## 1. Overall Project Phases

| Phase | Goal | Sprints |
|---|---|---|
| **A. Foundation** | Repo tooling, config system, domain models/interfaces, DI container | 1–2 |
| **B. Local Ingestion** | Upload → parse → chunk → embed → index, fully local | 3–5 |
| **C. Local RAG** | Search, retrieval, prompt orchestration, generation, citations, chat history | 6–10 |
| **D. Frontend (against local backend)** | Next.js chat + admin UI, dev-login auth | 11–14 |
| **E. Hardening** | Unit/integration/contract tests, Dockerized local stack | 15–16 |
| **F. Azure Providers** | Implement every Azure provider behind the same interfaces | 17–20 |
| **G. Cutover & Deploy** | Config-flip migration, Container Apps / Static Web Apps, monitoring | 21–22 |
| **H. Polish & Demo** | Edge cases, demo script, stretch backlog | 23 |

**Local MVP checkpoint** = end of Phase E (Sprint 16): full app runs with `docker-compose up`, no Azure account needed, governance/citations/chat history all real.
**Azure-ready checkpoint** = end of Phase G (Sprint 22): same app, same UI, `PROVIDER_*=azure` everywhere, deployed.

**Note on Sprint 6:** originally scoped as a single "LLM Provider + Retrieval Service + Prompt Orchestration + Citations" sprint. Split during execution into Sprint 6 (pure-retrieval `SearchService` + `POST /api/v1/search`, no LLM — prove the embed → vector-search → ACL-filter path end to end and callable over HTTP before generation exists) and Sprint 7 (`OpenAILLMService`, BM25/RRF hybrid retrieval, prompt orchestration, citations, building on Sprint 6's `SearchService`). Every sprint number from the original 6 onward shifted by +1 to make room; see §21 for the current breakdown.

---

## 2. Sprint Planning

See **§21 Sprint Breakdown** at the bottom — this is the actionable, task-by-task section. Sprints 1–9 (Phases A–C, the immediate work) are broken down to full 30–90 min task granularity now. Sprints 10–22 are scoped at objective + task-title level; each gets expanded to the same granularity in this same plan doc immediately before it starts, since specifics may shift once earlier sprints surface real constraints — planning sprint 22 today in full detail would mostly be fiction.

---

## 3. Folder Structure

Backend dependency/environment management uses **`uv`** throughout: `backend/.venv` is a virtual environment fully isolated to this project (never the system Python, never shared with `frontend/` or any other project). `pyproject.toml` + a committed `uv.lock` are the single source of truth for what's installed; every dependency is added via `uv add <package>` (or `uv add --dev <package>`), never a bare `pip install`; every command runs via `uv run ...`.

```
backend/
  app/
    api/
      v1/
        ingest.py little wrapper: parse multipart → call IngestionService
        admin.py
        chat.py           # SSE endpoint
        auth.py           # /auth/dev-login (local), token exchange (azure)
        health.py
      deps.py             # FastAPI Depends() providers pulling from ProviderContainer
    core/
      config.py           # Settings (pydantic-settings)
      container.py        # ProviderContainer — builds local/azure impls from Settings
      logging.py
      security.py         # JWT encode/decode, current-user dependency
      exceptions.py        # domain exception -> HTTP mapping
    domain/
      models/             # Document, Chunk, ChatMessage, ChatSession, User, Citation, SearchResult
      interfaces/          # ABCs — see §4
      services/            # IngestionService, ChunkingService, RetrievalService,
                            # ChatService, CitationService, AdminService, SecurityFilterBuilder
    providers/
      local/               # LocalFilesystemStorageService, LocalPdfParserService,
                            # ChromaVectorSearchService, OpenAIEmbeddingService,
                            # OpenAILLMService, SqliteChatHistoryRepository,
                            # SqliteDocumentMetadataRepository, SqliteAuditLogRepository,
                            # MockIdentityProvider
      azure/               # AzureBlobStorageService, AzureDocumentIntelligenceService,
                            # AzureAISearchService, AzureOpenAIEmbeddingService,
                            # AzureOpenAILLMService, CosmosChatHistoryRepository,
                            # CosmosDocumentMetadataRepository, CosmosAuditLogRepository,
                            # EntraIdIdentityProvider
    main.py                # FastAPI app factory, CORS, startup wiring
  tests/
    unit/                  # one file per provider/service, mocks for everything else
    integration/            # real local providers wired together, temp dirs / in-memory sqlite
    contract/                # shared ABC-conformance suite, parametrized over [local, azure(mocked)]
  alembic/ (optional, see §6) or a simple create_all() bootstrap — decided in Sprint 5
  pyproject.toml
  uv.lock                  # committed — pins resolved versions for reproducible installs
  .venv/                    # uv-managed virtual environment, isolated to backend/, gitignored
  Dockerfile
  .env.example

frontend/
  app/
    (chat)/page.tsx
    (admin)/admin/page.tsx
    api/
      auth/route.ts        # thin proxy to FastAPI /api/v1/auth/*
      chat/route.ts         # thin SSE proxy to FastAPI /api/v1/chat
    layout.tsx
  components/
    chat/                   # MessageList, MessageInput, CitationFooter
    admin/                  # UploadForm (tag-gated), DocumentTable, AuditLogTable
    ui/                     # shadcn generated components
  lib/
    api-client.ts           # typed fetch wrapper, base URL from env
    types.ts                # mirrors backend Pydantic models
    auth.ts                 # session cookie helpers
  __tests__/
  package.json
  Dockerfile
  .env.example

infra/                      # Bicep modules, one per Azure service, Sprint 17
scripts/                    # seed_sample_docs.py, migrate_local_to_azure.py, derive_threshold.py
sample_docs/                 # created Sprint 1 — 3-5 sample PDFs/docx for pipeline validation
docker-compose.yml           # Sprint 16
```

---

## 4. Backend Architecture

**Pattern:** Clean Architecture. `domain/` has zero third-party imports (stdlib + pydantic only). `providers/` implement `domain/interfaces/`. `api/` routers depend on `domain/services/` via FastAPI `Depends()`, never instantiate providers directly.

**Core Interfaces Reference** (`domain/interfaces/`, one ABC per file):

- `StorageService`: `upload(content: bytes, path: str) -> str` (returns URI) · `download(uri: str) -> bytes` · `delete(uri: str) -> None`
- `DocumentParserService`: `parse(content: bytes, filename: str) -> ParsedDocument` (text blocks tagged with page/section)
- `EmbeddingService`: `embed(texts: list[str]) -> list[list[float]]`
- `VectorSearchService`: `index(chunks: list[EmbeddedChunk]) -> None` · `search(query_embedding: list[float], acl_filter: SecurityFilter, top_k: int) -> list[SearchResult]` · `delete_by_document(document_id: str) -> None`
- `LLMService`: `stream_complete(messages: list[Message]) -> AsyncIterator[str]` · `complete(messages: list[Message]) -> str` (used for query rewriting)
- `IdentityProvider`: `validate_token(token: str) -> UserContext` (+ local-only `dev_login(user_id: str) -> str`)
- `ChatHistoryRepository`: `get_recent(session_id, limit) -> list[ChatMessage]` · `save(message: ChatMessage) -> None` · `list_sessions(user_id) -> list[ChatSession]`
- `DocumentMetadataRepository`: `save(doc: Document) -> None` · `get(id) -> Document` · `list(filter) -> list[Document]` · `update_status(id, status) -> None` · `delete(id) -> None`
- `AuditLogRepository`: `append(entry: AuditEntry) -> None` · `list(filter) -> list[AuditEntry]`

`domain/services/security_filter_builder.py` is a **plain function**, not a provider: `build_filter(groups: list[str]) -> SecurityFilter` — a provider-agnostic representation each `VectorSearchService` implementation translates into its own filter syntax (Chroma `where` clause vs. Azure Search OData). This is the "one shared, exported function" called for from `docs/ARCHITECTURE.md` §4.2.

**DI:** `core/container.py` defines `ProviderContainer`, built once at startup from `Settings`:
```python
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
A factory function inspects `settings.PROVIDER_*` (each independently switchable, e.g. `PROVIDER_VECTOR_SEARCH=local|azure`) and instantiates the right concrete class per field. Stored on `app.state.container`; routers pull services via a small `Depends(get_container)` plus attribute access — no heavy DI framework needed, no service locator antipattern (only `container.py` and `api/deps.py` know concrete types).

**Objective:** one runtime object graph, swappable per-field via env vars, with zero `if provider == "azure"` branching anywhere outside `container.py`.
**Files to create:** `domain/interfaces/*.py`, `domain/models/*.py`, `core/container.py`, `api/deps.py`.
**Dependencies:** `pydantic`, `pydantic-settings`.
**Expected output:** importable interface package with no provider yet wired.
**Acceptance criteria:** `mypy`/`pyright` clean; no file under `domain/` imports `openai`, `azure_*`, or `chromadb`.
**Testing strategy:** static import-boundary test (a test that walks `domain/` source files and fails if a forbidden import is found).
**Risks:** over-engineering the DI container before there's more than 2 providers — mitigated by keeping it a plain dataclass-style container, not a generic IoC framework, until real pain justifies one.

---

## 5. Frontend Architecture

Next.js 15 App Router + TypeScript + Tailwind + shadcn/ui. **No Azure/OpenAI SDKs in the frontend at all** — every `/api/*` Route Handler is a thin authenticated proxy to FastAPI:

- `app/api/auth/route.ts` → local phase: posts to FastAPI `/api/v1/auth/dev-login`, sets an httpOnly session cookie. Azure phase: swaps to MSAL redirect flow, still terminates at a FastAPI-issued/validated session.
- `app/api/chat/route.ts` → reads session cookie, forwards `{session_id, message}` to FastAPI `/api/v1/chat`, pipes the SSE stream back untouched.

**Objective:** UI + auth-session plumbing only; zero business logic, zero duplicated provider abstraction in TypeScript.
**Files to create:** `app/(chat)/page.tsx`, `app/(admin)/admin/page.tsx`, `app/api/auth/route.ts`, `app/api/chat/route.ts`, `components/chat/*`, `components/admin/*`, `lib/api-client.ts`, `lib/types.ts`.
**Dependencies:** `next`, `react`, `tailwindcss`, `shadcn/ui` components (`button`, `input`, `card`, `table`, `dialog`, `badge`, `toast`).
**Expected output:** chat UI that streams tokens and renders a citation footer; admin UI that blocks upload submission until ACL tags are chosen.
**Acceptance criteria:** no `fetch` call in `components/` or `app/` targets anything other than same-origin `/api/*`; Lighthouse/basic a11y pass on chat page.
**Testing strategy:** component tests (Vitest + React Testing Library) for MessageList/CitationFooter/UploadForm tag-gating; Playwright smoke test for full chat round-trip against a running local backend.
**Risks:** SSE-through-Next.js-proxy can be finicky with buffering — mitigated by explicitly disabling response buffering on the proxy route and testing streaming early (Sprint 13), not after the UI is built.

---

## 6. Database Design

**Local — SQLite** (`backend/data/app.db`, SQLAlchemy async models):

| Table | Key columns |
|---|---|
| `mock_users` | `id, email, display_name, groups (JSON list)` — seed data for dev-login |
| `documents` | `id (uuid), filename, content_type, storage_uri, acl_tags (JSON list), status (enum: uploaded/parsing/chunking/embedding/indexed/failed), uploaded_by, uploaded_at, updated_at, error_message` |
| `chat_sessions` | `id (uuid), user_id, title, created_at, updated_at` |
| `chat_messages` | `id (uuid), session_id FK, role (user/assistant), content, citations (JSON), created_at` |
| `audit_log` | `id (uuid), user_id, query, rewritten_query, retrieved_chunk_ids (JSON), answer_snippet, latency_ms, timestamp` |

No migrations tool needed for hackathon scope — `Base.metadata.create_all()` on startup is sufficient (decided in Sprint 5; revisit only if schema churn becomes painful).

**Local — Chroma** (`backend/data/chroma/`, one persistent collection `document_chunks`): each entry = chunk text + embedding + metadata `{document_id, filename, page, section, acl_tags (comma-joined string — Chroma `where` filters need scalar types), chunk_index}`.

**Azure — mirrors the same logical entities:**
- Cosmos DB containers: `Documents` (pk `/id`), `ChatSessions` + `ChatMessages` (pk `/sessionId`), `AuditLog` (pk `/userId`) — schemaless, same fields as the SQLite tables.
- Azure AI Search index: same chunk fields as Chroma metadata, plus vector field config for hybrid + semantic ranker.

**Objective:** one domain-level schema, two physical backings, invisible to `domain/services/`.
**Files to create:** `providers/local/sqlite_models.py`, `providers/local/sqlite_*_repository.py`, `providers/local/chroma_vector_search_service.py`.
**Dependencies:** `sqlalchemy[asyncio]`, `aiosqlite`, `chromadb`.
**Expected output:** repositories that satisfy the `domain/interfaces/` ABCs, tested independent of any API route.
**Acceptance criteria:** contract test suite (§14) passes against the SQLite repos.
**Testing strategy:** unit tests with an in-memory SQLite DB (`sqlite+aiosqlite:///:memory:`) and a temp-dir Chroma client.
**Risks:** Chroma `where` filter syntax for multi-value ACL matching (a chunk tagged `["Finance","AllEmployees"]` matching a user in `["HR","AllEmployees"]`) needs an explicit "any overlap" query, not exact match — flagged as a design detail to nail down in Sprint 4, not discovered mid-Sprint-7 (this same "any overlap" semantics is what Sprint 6's `SearchService` already exercises via `ChromaVectorSearchService.search()`, just without a real `UserContext` behind it yet).

---

## 7. API Design

**FastAPI** (all under `/api/v1`):

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/ingest` | uploader/admin | multipart upload + required `acl_tags[]`; rejects with 422 if tags missing |
| GET | `/admin/documents` | admin | list docs + status |
| DELETE | `/admin/documents/{id}` | admin | delete doc + purge vector store entries |
| POST | `/admin/documents/{id}/reindex` | admin | re-run ingestion pipeline |
| GET | `/admin/audit-log` | admin | paginated |
| POST | `/chat` | any authenticated user | `{session_id, message}` → SSE stream of tokens + final citation footer event |
| GET | `/chat/sessions` | user | own sessions |
| GET | `/chat/sessions/{id}/messages` | user | history |
| POST | `/auth/dev-login` | public, **disabled when `PROVIDER_IDENTITY=entra`** | body `{user_id}` from seeded `mock_users`, returns JWT |
| GET | `/health` | public | liveness/readiness incl. provider wiring status |

**Next.js:** `POST /api/auth`, `POST /api/chat` — thin proxies as described in §5.

**Objective:** stable HTTP contract that doesn't change across the local→Azure swap (only what's behind it changes).
**Files to create:** `api/v1/*.py`, `api/deps.py`, Pydantic request/response schemas in `domain/models/`.
**Dependencies:** `fastapi`, `python-multipart`, `sse-starlette` (or FastAPI's native `StreamingResponse`).
**Expected output:** OpenAPI schema auto-generated at `/docs`, usable to generate the TS `types.ts` by hand or via `openapi-typescript`.
**Acceptance criteria:** every route has a Pydantic response model (no bare dicts); every mutating route requires auth.
**Testing strategy:** `httpx.AsyncClient` + `pytest-asyncio` route tests, one happy-path + one 401/403 + one validation-error test per route.
**Risks:** SSE + auth middleware ordering (token must be validated before the stream starts, not mid-stream) — call out explicitly in Sprint 10's task list.

---

## 8. Authentication Strategy

**Local phase:** `MockIdentityProvider` — dev-login screen lists seeded `mock_users` (e.g. `alice@finance` in `["Finance","AllEmployees"]`, `bob@hr` in `["HR","AllEmployees"]`). Selecting one calls `/api/v1/auth/dev-login`, which issues an HS256 JWT (dev-only secret from `.env`) embedding `sub`, `email`, `groups`. `core/security.py`'s `get_current_user` FastAPI dependency validates it and returns a `UserContext` — the **same type** the Azure path produces.

**Azure phase:** `EntraIdIdentityProvider` validates tokens issued by Entra ID (MSAL on the frontend) against Entra's JWKS endpoint, extracting group claims (falling back to a Microsoft Graph call if the token has a groups-overage claim rather than inline groups). Same `UserContext` shape out.

Because `RetrievalService` and `SecurityFilterBuilder` only ever see `UserContext.groups: list[str]`, **no retrieval code changes when auth is swapped** — this is the actual proof-point that the provider-abstraction goal was met, not just the storage/embedding layers.

**Objective:** exercise real security trimming from Sprint 9 onward, without an Entra ID tenant.
**Files to create:** `domain/interfaces/identity_provider.py`, `providers/local/mock_identity_provider.py`, `providers/local/sqlite_models.py::MockUser` seed data, `core/security.py`.
**Dependencies:** `python-jose` or `pyjwt`.
**Expected output:** two seeded users with non-overlapping groups, both able to log in and get materially different retrieval results.
**Acceptance criteria:** a document tagged `["HR"]` is retrievable by `bob@hr` and never appears (not just "not cited" — not present in the retrieved set at all) for `alice@finance`.
**Testing strategy:** integration test asserting the above directly against `VectorSearchService.search()`.
**Risks:** if `SecurityFilterBuilder` is skipped "just for local testing" it'll quietly stay skipped — mitigated by making `RetrievalService.search()`'s signature require a non-optional `UserContext`, so there is no code path that compiles without one (mirrors the "no query without user context" convention at the type level).

---

## 9. RAG Pipeline (End-to-End)

`Upload → Parse → Chunk → Embed → Index` (ingestion, §10) feeds `Query → Rewrite → Retrieve → Assemble Prompt → Generate → Validate Citations → Persist` (retrieval+chat, §11–17). Both are orchestrated by `domain/services/` classes that take the `ProviderContainer`'s interfaces as constructor args — never a concrete provider.

**Objective:** one `IngestionService` and one `ChatService`, each provider-agnostic, covering the full pipeline described in `docs/ARCHITECTURE.md` §4.1–4.2.
**Files to create:** `domain/services/ingestion_service.py`, `domain/services/chat_service.py`.
**Dependencies:** all interfaces from §4.
**Expected output:** two orchestration classes with no I/O of their own — every I/O call is `await self._some_interface.method(...)`.
**Acceptance criteria:** both classes are fully unit-testable with hand-written fakes implementing the ABCs, no real DB/network in their unit tests.
**Testing strategy:** unit tests using in-memory fake providers; separately, integration tests using real local providers (§14).
**Risks:** orchestration classes becoming god-objects — mitigated by extracting `CitationService` and `SecurityFilterBuilder` as separate collaborators rather than inlining everything into `ChatService`.

---

## 10. Document Ingestion Pipeline

Per `docs/ARCHITECTURE.md` §4.1, unchanged in spirit, swapped to local providers:

1. Upload via `/api/v1/ingest` (multipart file + required `acl_tags[]`) → `LocalFilesystemStorageService.upload()` writes to `backend/data/uploads/`.
2. `LocalPdfParserService.parse()` (using `pypdf`/`pdfplumber` for text+tables, falling back to a plain-text reader for `.docx` via `python-docx`) extracts text blocks tagged with page/section where available.
3. `ChunkingService.chunk()` — ~500–800 tokens, ~100 token overlap, prefers section/heading boundaries (per convention), pure logic, no provider needed.
4. `OpenAIEmbeddingService.embed()` batches chunk texts.
5. `ChromaVectorSearchService.index()` writes chunks+embeddings+metadata (`document_id, filename, page/section, acl_tags, chunk_index`).
6. `DocumentMetadataRepository` status transitions: `uploaded → parsing → chunking → embedding → indexed` (or `failed` with `error_message`).

**Objective:** identical contract to the future Azure version — refuses to index without ACL tags, always.
**Files to create:** `providers/local/local_filesystem_storage_service.py`, `providers/local/local_pdf_parser_service.py`, `domain/services/chunking_service.py`, `domain/services/ingestion_service.py`.
**Dependencies:** `pypdf`, `pdfplumber`, `python-docx`, `tiktoken` (token counting for chunk sizing).
**Expected output:** running the pipeline against `sample_docs/` produces indexed, queryable chunks.
**Acceptance criteria:** 3–5 sample docs (PDF, docx, one scanned/image-heavy PDF) all reach `indexed` status; a doc uploaded without `acl_tags` is rejected with a 422 before any parsing happens.
**Testing strategy:** integration test that ingests every file in `sample_docs/` and asserts final status + non-zero chunk count each.
**Risks:** the scanned/image-heavy PDF likely yields poor/no text from `pypdf` locally (no OCR) — Azure Document Intelligence handles this later; document the gap explicitly rather than silently accepting empty chunks, and fail that document's status to `failed` with a clear `error_message` instead of indexing an empty doc.

---

## 11. Retrieval Pipeline

Per `docs/ARCHITECTURE.md` §4.2 steps 2–3, adapted for Chroma (which is vector-only, unlike Azure AI Search's built-in hybrid + semantic reranker):

1. `ChatService` loads recent history via `ChatHistoryRepository.get_recent()`.
2. `LLMService.complete()` rewrites the latest user turn into a standalone query using history.
3. `RetrievalService.search()`:
   - embeds the rewritten query,
   - runs Chroma vector similarity search,
   - runs a local BM25 keyword pass (`rank_bm25` over the same chunk corpus) as an approximation of Azure Search's keyword leg,
   - combines both rankings via **Reciprocal Rank Fusion (RRF)** to approximate "hybrid search,"
   - applies `SecurityFilterBuilder.build_filter(user.groups)` as a Chroma `where` clause **before** ranking, not as a post-filter.
4. If the top fused score is below a locally-derived threshold constant, skip generation and return the fixed "not found in knowledge base" response (mirrors the Azure semantic-reranker threshold from `docs/ARCHITECTURE.md`, but explicitly documented as a **local proxy metric**, to be re-derived against Azure AI Search's real reranker score in Sprint 19 — these two thresholds are not numerically comparable). Sprint 6's `SearchService` already applies this same `RETRIEVAL_NO_MATCH_THRESHOLD` constant as a per-result cutoff, ahead of the fused-ranking version landing here in Sprint 7.

**Objective:** best-effort local hybrid search that exercises the full retrieval contract (`RetrievalService.search(query, user) -> list[SearchResult]`) so `ChatService` never needs to know it isn't talking to Azure AI Search.
**Files to create:** `domain/services/retrieval_service.py`, `domain/services/security_filter_builder.py`.
**Dependencies:** `rank_bm25`.
**Expected output:** ranked, security-filtered `SearchResult` list with score, chunk text, and citation metadata.
**Acceptance criteria:** known-answerable test questions against `sample_docs/` return the correct source chunk in the top 3; known-unanswerable questions fall below threshold and trigger the fallback response.
**Testing strategy:** a fixed test-question set (§9 pattern from `docs/ARCHITECTURE.md`) run as an integration test asserting expected-document-in-top-k.
**Risks:** RRF+BM25 is a genuine approximation, not a drop-in for Azure's semantic reranker — flagged so nobody mistakes "local retrieval quality" for "final retrieval quality" when demoing before Azure is wired up.

---

## 12. Chunking Strategy

Unchanged from `docs/ARCHITECTURE.md` §8: ~500–800 tokens per chunk (measured via `tiktoken`, `cl100k_base` encoding as a stand-in for whatever Azure OpenAI model ends up counted against), ~100 token overlap, prefer splitting on section/heading boundaries detected during parsing over arbitrary token cutoffs. Implemented once in `domain/services/chunking_service.py`, used identically regardless of which `DocumentParserService`/`VectorSearchService` is active — chunking is pure logic, not a provider.

**Objective / Files / Dependencies / Expected output:** see §10 (ingestion) — chunking is a sub-step, not a separate pipeline.
**Acceptance criteria:** chunk boundaries never split mid-sentence when a section boundary is available within tolerance; overlap is verifiable by checking adjacent chunks share the tail/head token range.
**Testing strategy:** unit tests with synthetic `ParsedDocument` fixtures of known structure (headings at known offsets).
**Risks:** parser output quality varies (plain-text fallback for `.docx` may not preserve headings) — chunking degrades gracefully to token-count-only splitting when no structure is detected, rather than erroring.

---

## 13. Embedding Strategy

`EmbeddingService.embed(texts) -> list[list[float]]`, local implementation = `OpenAIEmbeddingService` calling `text-embedding-3-small` via the real OpenAI API (per the resolved fork point). Batches requests (OpenAI allows multiple inputs per call) to avoid one-call-per-chunk. Azure phase swaps to `AzureOpenAIEmbeddingService` — same model, same vector dimensionality, so **no reindex-format change**, only a reindex-location change (Chroma → Azure AI Search) is needed at cutover.

**Objective:** identical embedding space local and Azure, so retrieval quality tuning done locally transfers.
**Files to create:** `providers/local/openai_embedding_service.py`.
**Dependencies:** `openai` SDK.
**Expected output:** 1536-dim vectors (text-embedding-3-small) stored alongside chunk metadata.
**Acceptance criteria:** embedding call batching keeps ingestion of a 50-page PDF under a reasonable API-call count (not one call per chunk).
**Testing strategy:** unit test with a mocked OpenAI client asserting batching behavior; one live smoke test (manual, costs a few cents) confirming real vectors come back with expected dimensionality.
**Risks:** OpenAI API cost/rate limits during heavy local ingestion testing — mitigated by caching embeddings per content-hash during dev so re-running ingestion on the same `sample_docs/` doesn't re-embed unchanged text.

---

## 14. Vector Search Strategy

Local: `ChromaVectorSearchService` using a persistent `PersistentClient` (`backend/data/chroma/`), one collection, metadata-filtered queries for ACL enforcement, combined with BM25 + RRF per §11 for the hybrid approximation. Azure: `AzureAISearchService` using native vector + BM25 + semantic reranker in one query, `SecurityFilter` translated to an OData `filter` expression. Both satisfy the identical `VectorSearchService` ABC.

**Objective / Files:** `providers/local/chroma_vector_search_service.py` (Sprint 4), `providers/azure/azure_ai_search_service.py` (Sprint 19).
**Dependencies:** `chromadb` (local), `azure-search-documents` (azure, later).
**Expected output:** `search()` returns ranked, ACL-filtered `SearchResult` objects regardless of backend.
**Acceptance criteria:** contract test suite (§21 Sprint 15) passes against Chroma; re-passes against a mocked/live Azure Search instance in Sprint 19 without modification.
**Testing strategy:** contract tests parametrized over both implementations (Azure run gated behind an env flag / `pytest.mark.azure`, skipped by default).
**Risks:** ACL "any group overlap" semantics must be identical between Chroma `where` clauses and Azure OData filters — implement `SecurityFilterBuilder` output as a small structured object (e.g. `SecurityFilter(any_of_tags=[...])`) that each provider translates, rather than a raw string, to keep the two translations honest against the same input shape.

---

## 15. Prompt Orchestration

System prompt enforces the grounding rule verbatim from `docs/ARCHITECTURE.md` §8: answer only from retrieved context; explicitly say so if nothing relevant was retrieved; never fall back to general knowledge. Top-k `SearchResult`s are injected in ranked order, each tagged `[1]`, `[2]`, … by injection order (not by any other numbering), and the user's rewritten query is appended. Managed by `domain/services/prompt_builder.py` — a pure function `build_messages(history, context_chunks, query) -> list[Message]`, independent of which `LLMService` executes it.

**Objective:** one prompt-construction function, testable without any LLM call.
**Files to create:** `domain/services/prompt_builder.py`.
**Dependencies:** none beyond domain models.
**Expected output:** deterministic `list[Message]` given the same inputs.
**Acceptance criteria:** citation numbering in the prompt always matches injection order 1..k with no gaps.
**Testing strategy:** pure unit tests, no mocking needed.
**Risks:** prompt-length overflow with large top-k or long history — mitigated by a token-budget trim step (see §17) applied before `build_messages` is called, not inside it.

---

## 16. Conversation History

`ChatHistoryRepository` persists every turn (`SqliteChatHistoryRepository` locally, `CosmosChatHistoryRepository` on Azure). `ChatService` loads the last N turns (constant, e.g. `HISTORY_MAX_TURNS = 10`) for query rewriting and prompt context; if the running token count exceeds a budget (`HISTORY_TOKEN_BUDGET`, e.g. ~2000 tokens via `tiktoken`), older turns are trimmed first — decided as a concrete constant during Sprint 8, not deferred.

**Objective:** follow-up questions resolve correctly ("what about last year?" after a policy question) without unbounded prompt growth.
**Files to create:** `providers/local/sqlite_chat_history_repository.py`, history-trim logic inside `chat_service.py`.
**Dependencies:** `tiktoken`.
**Expected output:** a 2-turn follow-up test conversation resolves the second question correctly using history.
**Acceptance criteria:** history never causes the assembled prompt to exceed the model's context budget in testing.
**Testing strategy:** integration test with a scripted 3-message conversation, asserting the rewritten query for turn 3 references entities only mentioned in turn 1.
**Risks:** trimming strategy (drop-oldest vs. summarize-oldest) — start with drop-oldest for simplicity; only add summarization if testing shows follow-ups regularly reference turns beyond the budget.

---

## 17. Citation Generation

`CitationService` maps each retrieved chunk to a footer entry `{document_name, section/page, source_uri}`, keyed by its `[n]` injection number. Because valid citation numbers are bounded by the actual top-k sent to the prompt, validation is a closed check: after the LLM finishes streaming (buffered server-side before the final SSE `citations` event, since footer correctness matters more than shaving the last render step off latency), scan the answer text for `[n]` markers and drop/flag any `n` outside `1..k` — this can only happen from model error, never from a real source, so no orphaned/fabricated citation number ever reaches the UI.

**Objective:** never render a citation number without a matching, real footer entry.
**Files to create:** `domain/services/citation_service.py`.
**Dependencies:** none beyond domain models.
**Expected output:** `(cleaned_answer_text, footer: list[Citation])` pair.
**Acceptance criteria:** an adversarial test (LLM output hand-crafted to contain `[7]` when only 3 chunks were retrieved) results in `[7]` being stripped, not rendered as a dead link.
**Testing strategy:** unit tests over hand-written answer strings with known-good and known-bad citation markers.
**Risks:** buffering the full answer before validating citations trades a little perceived latency for correctness — acceptable given "never fabricate a citation" is a hard requirement; revisit only if demo latency feedback says otherwise.

---

## 18. Admin Dashboard

Document list with status (`uploaded/parsing/.../indexed/failed`), delete (purges both `DocumentMetadataRepository` and `VectorSearchService`), reindex (re-runs `IngestionService` from the stored file), and an audit log table (`user, query, rewritten_query, retrieved_chunk_ids, latency, timestamp`). Upload form **blocks submission** until at least one ACL tag is selected — a UI-level enforcement of the "ACL tags are never inferred" convention, backed by the same 422 enforcement server-side.

**Objective:** admin can manage the corpus and see who asked what, without touching a database directly.
**Files to create:** `components/admin/UploadForm.tsx`, `components/admin/DocumentTable.tsx`, `components/admin/AuditLogTable.tsx`, `app/(admin)/admin/page.tsx`.
**Dependencies:** shadcn `table`, `dialog`, `badge`, `select` (tag picker), `toast`.
**Expected output:** functional admin page against the local backend.
**Acceptance criteria:** attempting to submit the upload form with zero tags selected is blocked client-side (disabled submit) **and** server-side (422) — both checked, since client-side alone isn't a real control.
**Testing strategy:** component test for the tag-gating; Playwright test for the full upload→appears-in-list→reindex→delete flow.
**Risks:** none significant — this is the most conventional CRUD-shaped piece of the system.

---

## 19. Deployment Strategy

**Local phase:** `docker-compose.yml` with two services (`backend`, `frontend`), named volumes for `backend/data/chroma` and `backend/data/app.db`/uploads, `.env` files per service. One-command `docker-compose up` demo (Sprint 16).
**Azure phase:** `backend` → Azure Container Apps (Dockerfile already exists from local phase, minimal changes); `frontend` → Azure Static Web Apps with its linked-API pattern pointing at Container Apps; secrets sourced from Key Vault via managed identity, not `.env`, in Azure; App Insights SDK wired into both via `APPLICATIONINSIGHTS_CONNECTION_STRING`.

**Objective:** the same two Dockerfiles serve local dev and Azure prod — no separate "prod Dockerfile."
**Files to create:** `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `infra/*.bicep` (Sprint 17).
**Dependencies:** Docker, Azure CLI (later).
**Expected output:** local: full stack via one command. Azure: `az deployment group create` provisions everything; CI/CD pushes images to Container Apps and static assets to Static Web Apps.
**Acceptance criteria:** a fresh clone + `docker-compose up` + seeded `sample_docs/` reproduces a working demo with no manual steps beyond setting an `OPENAI_API_KEY`.
**Testing strategy:** the Sprint 16 "fresh clone" test is itself the acceptance test — run it on a clean checkout, not just the dev machine that built it.
**Risks:** Azure Static Web Apps' linked-API model has specific routing conventions (`/api/*` reserved) that may collide with the Next.js proxy routes already named `/api/auth`, `/api/chat` — verify this explicitly in Sprint 22 before assuming the local routing scheme ports over unchanged.

---

## 20. Azure Migration Strategy

Because every external dependency sits behind an interface with a `PROVIDER_*` switch, migration is: (1) implement each `providers/azure/*` class against the existing ABC (Sprints 17–19), (2) flip the relevant env var(s) — they're independent, so this can be done one service at a time, e.g. swap only `PROVIDER_EMBEDDING=azure` first and verify before touching vector search, (3) **re-ingest** `sample_docs/` through the now-Azure pipeline (local Chroma data does not transfer — it's not a data migration, it's a re-run of `IngestionService` against new providers), (4) re-derive the retrieval no-match threshold empirically against Azure AI Search's real semantic reranker score (the local RRF-based threshold from §11 is not the same metric), record the derivation and the constant in `.claude/CLAUDE.md` per convention, (5) run the fixed test-question set (§11, §9 of `docs/ARCHITECTURE.md`) against Azure and confirm parity with local results before calling cutover complete.

**Objective:** a checklist-driven, reversible cutover — local providers stay in the codebase as a fallback/offline-dev mode, not deleted.
**Files to create:** `scripts/migrate_local_to_azure.py` (re-ingestion runner), `scripts/derive_threshold.py`.
**Dependencies:** all Azure provider packages, live Azure resources (Sprint 17 infra).
**Expected output:** a short runbook (added to `docs/`) any team member can follow to flip providers one at a time.
**Acceptance criteria:** the fixed test-question set produces citation-correct answers against Azure providers, and the two governance test users (§8) still get correctly different retrieval results.
**Testing strategy:** the Sprint 21 cutover sprint *is* the test — side-by-side local-vs-Azure answer comparison on the same question set.
**Risks:** biggest realistic risk is silent behavior drift (e.g., Azure Search's real semantic reranker scoring differently enough that the old "known answerable" questions now trip the not-found fallback) — mitigated by re-running the full fixed test-question set rather than spot-checking a few questions.

---

## 21. Sprint Breakdown

Tasks are sized 30–90 minutes. Sprints 1–9 are fully detailed (immediate execution path — Phases A–C). Sprints 10–22 are scoped below at objective + task-title level and will be expanded to this same Task/Files/Done-when detail in this plan doc right before each one starts.

### Sprint 1 — Environment & Tooling Setup

**Task 1 — Initialize git + baseline structure**
Files: `.gitignore`, `sample_docs/` (create, add a `.gitkeep` or first sample file), `.agents/skills/.gitkeep` (currently untracked empty dirs)
Done when: `git init` run, initial commit captures `docs/`, `.claude/`, `backend/`, `frontend/`, `infra/`, `scripts/`, `sample_docs/` (with placeholders so git tracks the empty dirs).

**Task 2 — Backend project init (uv-managed, isolated environment)**
Files: `backend/pyproject.toml`, `backend/.python-version`, `backend/app/__init__.py` and `__init__.py` in every existing empty subfolder (`core/`, `routers/`→rename to `api/`, `services/`→ becomes `domain/services/`)
Done when: `uv init` (or a hand-written `pyproject.toml`) followed by `uv venv` creates an isolated `backend/.venv` scoped only to this project — no dependency is ever installed into a global/system Python or shared across projects; `uv run python -c "import app"` succeeds with no source files yet beyond `__init__.py`s; `backend/.venv/` is added to `.gitignore` and `uv.lock` is committed.

**Task 3 — Backend tooling**
Files: `backend/pyproject.toml` (via `uv add --dev ruff mypy pytest pytest-asyncio`), `backend/.pre-commit-config.yaml` (optional)
Done when: `uv run ruff check .` and `uv run pytest` both run clean (zero tests, zero errors) inside `backend/`. Every later sprint installs dependencies the same way — `uv add <package>` or `uv add --dev <package>` — never a bare `pip install`, so `pyproject.toml`/`uv.lock` stay the single source of truth for what's installed.

**Task 4 — Frontend project init**
Files: `frontend/` — run `create-next-app` (TS, Tailwind, App Router), then `npx shadcn@latest init`
Done when: `npm run dev` serves the default Next.js page at `localhost:3000`.

**Task 5 — Frontend tooling**
Files: `frontend/.eslintrc`, `frontend/vitest.config.ts`
Done when: `npm run lint` and `npm run test` (zero tests) both run clean.

**Task 6 — Env file scaffolding**
Files: `backend/.env.example`, `frontend/.env.example`
Done when: both files list every env var from `docs/ARCHITECTURE.md` §6 plus the new `PROVIDER_*` switches, with placeholder/comment values only, no secrets.

**Task 7 — Sample docs**
Files: `sample_docs/*` (3–5 files: at least one clean-text PDF, one `.docx`, one scanned/image-heavy PDF)
Done when: files are present and openable; scanned PDF is genuinely image-only (no embedded text layer), to legitimately test the local-parsing gap called out in §10.

---

### Sprint 2 — Backend Core: Config, Domain Models, Interfaces, DI

**Task 1 — Settings**
Files: `backend/app/core/config.py`
Done when: `Settings` (pydantic-settings) loads all `PROVIDER_*` fields + per-provider config fields from `.env`, with `Literal[...]` types so an invalid provider name fails fast at startup.

**Task 2 — Domain models**
Files: `backend/app/domain/models/{document,chunk,chat,user,citation,search_result}.py`
Done when: every model used across §4–20 exists as a Pydantic model with type hints; `mypy` clean.

**Task 3 — Interfaces batch 1 (storage/parsing/embedding)**
Files: `backend/app/domain/interfaces/{storage_service,document_parser_service,embedding_service}.py`
Done when: three ABCs defined per §4 signatures; a static test confirms no SDK imports anywhere under `domain/`.

**Task 4 — Interfaces batch 2 (search/llm/identity/repositories)**
Files: `backend/app/domain/interfaces/{vector_search_service,llm_service,identity_provider,chat_history_repository,document_metadata_repository,audit_log_repository}.py`
Done when: remaining six ABCs defined; import-boundary test (Task 3) still passes.

**Task 5 — SecurityFilter model + builder stub**
Files: `backend/app/domain/services/security_filter_builder.py`
Done when: `build_filter(groups: list[str]) -> SecurityFilter` exists with a real (not placeholder) implementation and a unit test.

**Task 6 — ProviderContainer skeleton**
Files: `backend/app/core/container.py`
Done when: `ProviderContainer` dataclass exists with all 9 interface-typed fields; a factory function raises `NotImplementedError` per field (providers land in Sprints 3–4) rather than silently returning `None`.

**Task 7 — FastAPI app factory**
Files: `backend/app/main.py`, `backend/app/api/deps.py`, `backend/app/api/v1/health.py`
Done when: `uvicorn app.main:app` boots; `GET /api/v1/health` returns 200 with provider-wiring status (even if it reports "not implemented" for now).

---

### Sprint 3 — Local Providers: Storage, Parser, Chunking

**Task 1 — LocalFilesystemStorageService**
Files: `backend/app/providers/local/local_filesystem_storage_service.py`
Done when: implements `StorageService`; unit test uploads/downloads/deletes a temp file via a temp dir fixture.

**Task 2 — LocalPdfParserService (text PDFs)**
Files: `backend/app/providers/local/local_pdf_parser_service.py`
Done when: parses a clean-text sample PDF into a `ParsedDocument` with page numbers; unit test asserts non-empty extracted text.

**Task 3 — Extend parser for .docx**
Files: same file, add `python-docx` branch keyed on file extension
Done when: sample `.docx` parses into a `ParsedDocument`; unit test passes.

**Task 4 — Parser failure handling for scanned PDF**
Files: same file
Done when: the scanned/image-only sample PDF returns a `ParsedDocument` with an explicit "no extractable text" signal (not a silent empty string) that `IngestionService` (Sprint 4) can turn into a `failed` status.

**Task 5 — ChunkingService**
Files: `backend/app/domain/services/chunking_service.py`
Done when: given a `ParsedDocument`, returns chunks respecting ~500–800 token size / ~100 overlap / heading-boundary preference; unit tests with synthetic fixtures per §12 acceptance criteria.

---

### Sprint 4 — Local Providers: Embedding + Vector Search + Ingestion Orchestration

**Task 1 — OpenAIEmbeddingService**
Files: `backend/app/providers/local/openai_embedding_service.py`
Done when: implements `EmbeddingService` using the `openai` SDK with request batching; unit test with a mocked client asserts batching; one manual live smoke test confirms real 1536-dim vectors.

**Task 2 — Content-hash embedding cache**
Files: same file or a small `providers/local/_embedding_cache.py`
Done when: re-embedding identical chunk text (same hash) on a second ingestion run skips the API call (verified by call-count assertion in a test with a mocked client).

**Task 3 — ChromaVectorSearchService: index()**
Files: `backend/app/providers/local/chroma_vector_search_service.py`
Done when: `index()` writes chunks+embeddings+metadata to a persistent Chroma collection; unit test confirms a written chunk is retrievable by ID.

**Task 4 — ChromaVectorSearchService: search() + ACL filter**
Files: same file
Done when: `search()` applies `SecurityFilter` as a Chroma `where` clause with "any tag overlap" semantics (per §6 risk note) before ranking; unit test with two chunks tagged differently confirms correct inclusion/exclusion per test user groups.

**Task 5 — IngestionService orchestration**
Files: `backend/app/domain/services/ingestion_service.py`
Done when: wires storage → parser → chunker → embedder → vector search → metadata-status updates end to end, driven purely by injected interfaces; unit test with hand-written fakes for all five interfaces.

**Task 6 — Wire real local providers into ProviderContainer**
Files: `backend/app/core/container.py`
Done when: `PROVIDER_STORAGE=local`, `PROVIDER_DOCUMENT_PARSER=local`, `PROVIDER_EMBEDDING=openai`, `PROVIDER_VECTOR_SEARCH=local` each resolve to Sprint 3–4's real classes; the `NotImplementedError` placeholders from Sprint 2 Task 6 are gone for these four.

**Task 7 — Integration test: full ingestion against sample_docs/**
Files: `backend/tests/integration/test_ingestion_pipeline.py`
Done when: every file in `sample_docs/` reaches `indexed` or an explicit `failed` (scanned PDF) status per §10 acceptance criteria.

---

### Sprint 5 — SQLite Repositories + Ingest API + Admin API

**Task 1 — SQLAlchemy models**
Files: `backend/app/providers/local/sqlite_models.py`
Done when: tables from §6 defined; `create_all()` runs against a temp DB with no errors.

**Task 2 — SqliteDocumentMetadataRepository**
Files: `backend/app/providers/local/sqlite_document_metadata_repository.py`
Done when: implements `DocumentMetadataRepository`; unit tests with in-memory SQLite cover save/get/list/update_status/delete.

**Task 3 — SqliteChatHistoryRepository + SqliteAuditLogRepository**
Files: `backend/app/providers/local/sqlite_chat_history_repository.py`, `sqlite_audit_log_repository.py`
Done when: both implement their ABCs; unit tests cover the same CRUD surface.

**Task 4 — Wire repositories into ProviderContainer**
Files: `backend/app/core/container.py`
Done when: `PROVIDER_METADATA_DB=sqlite` resolves all three repositories.

**Task 5 — POST /api/v1/ingest route**
Files: `backend/app/api/v1/ingest.py`
Done when: accepts multipart file + `acl_tags[]`, calls `IngestionService`, returns `document_id` + initial status; missing tags → 422 (§10 acceptance criteria); route test covers both paths.

**Task 6 — Admin routes: list/delete/reindex**
Files: `backend/app/api/v1/admin.py`
Done when: `GET/DELETE /admin/documents`, `POST /admin/documents/{id}/reindex` implemented against `DocumentMetadataRepository` + `IngestionService` + `VectorSearchService.delete_by_document`; route tests for each.

**Task 7 — Admin audit-log route**
Files: same file
Done when: `GET /admin/audit-log` returns paginated entries; route test with seeded fake entries.

---

### Sprint 6 — Search Service (Pure Retrieval, No Generation)

Split out of the original single "Sprint 6 — LLM Provider + Retrieval Service + Prompt Orchestration + Citations" sprint (its remaining scope moved to Sprint 7, below) so the full embed → vector-search → ACL-filter → ranked-results path is provable end to end over HTTP before any LLM/prompt/citation work begins. `SearchService` intentionally does not depend on `LLMService` and does no query rewriting, prompt assembly, or generation.

**Task 1 — SearchService**
Files: `backend/app/domain/services/search_service.py`
Done when: `search(query, top_k) -> list[SearchResult]` orchestrates `EmbeddingService.embed()` → `VectorSearchService.search()`, drops candidates below `RETRIEVAL_NO_MATCH_THRESHOLD`, and depends only on `EmbeddingService`/`VectorSearchService`/`DocumentMetadataRepository` interfaces — no `LLMService`, no prompt assembly. Because no `IdentityProvider` exists yet, the ACL filter passed to `VectorSearchService.search()` is built from every ACL tag currently present across `DocumentMetadataRepository.list()` (mirrors the already-unfiltered `GET /api/v1/documents` behavior pre-auth) rather than a real `UserContext.groups` — swapped for the real thing once auth lands (Sprint 9); unit tests cover ACL-filter construction, threshold filtering, and top_k override with hand-written fakes.

**Task 2 — POST /api/v1/search route + request/response models**
Files: `backend/app/api/v1/search.py`
Done when: `SearchRequest {query, top_k?}` → `SearchResponse {query, results: SearchResultResponse[]}` (`chunk_id/document_id/score/text/page_number/section_heading`); a below-threshold or empty-corpus query returns `results: []`, never a fabricated result — there's no generation step for anything to hallucinate from.

**Task 3 — Wire SearchService into DI**
Files: `backend/app/api/deps.py`, `backend/app/main.py`
Done when: `get_search_service()` builds `SearchService` from `ProviderContainer` (embedding, vector_search, doc_metadata) plus `Settings.retrieval_top_k`/`retrieval_no_match_threshold`, via the same `Depends()` pattern as `get_ingestion_service()` — `ProviderContainer` itself is untouched, since `SearchService` is an orchestration service, not a provider; `search.router` registered under `/api/v1`.

**Task 4 — Search audit logging**
Files: `backend/app/api/v1/search.py`
Done when: every `/api/v1/search` call appends an `AuditEntry` (`action="search.query"`) with `query`, `retrieved_chunk_ids`, `latency_ms`, and `top_k` (packed into `detail`, since `AuditEntry` has no dedicated `top_k` column — same convention `documents.py` uses for extra fields).

**Task 5 — Tests**
Files: `backend/tests/unit/test_search_service.py`, `backend/tests/integration/test_search_api.py`
Done when: unit tests cover ACL-filter construction, threshold cutoff, and top_k override against hand-written fakes; integration tests upload a real sample doc through the full local stack and assert `POST /api/v1/search` returns it, plus empty-corpus, validation, audit-log, and a real-`ChromaVectorSearchService` ACL-isolation case (a chunk indexed for a document `DocumentMetadataRepository` doesn't know about must not be searchable).

---

### Sprint 7 — LLM Provider + Retrieval Service + Prompt Orchestration + Citations

Builds on Sprint 6's `SearchService` rather than replacing it — this sprint adds generation, hybrid ranking, and citations on top of the same retrieval contract.

**Task 1 — OpenAILLMService**
Files: `backend/app/providers/local/openai_llm_service.py`
Done when: implements `LLMService.complete()` and `stream_complete()`; unit test with mocked client for both methods.

**Task 2 — Wire LLM provider into container**
Files: `backend/app/core/container.py`
Done when: `PROVIDER_LLM=openai` resolves to the real class.

**Task 3 — BM25 keyword index + RRF fusion**
Files: `backend/app/domain/services/retrieval_service.py` (or a helper module)
Done when: given a corpus and a query, returns an RRF-fused ranking combining Chroma vector results + BM25 results; unit test with a synthetic small corpus verifies fusion order is sane.

**Task 4 — RetrievalService.search() with ACL + threshold**
Files: same file
Done when: full method signature `search(query, user) -> list[SearchResult]` implemented, threshold constant applied, falls back correctly below threshold; integration test against `sample_docs/` per §11 acceptance criteria (known-answerable / known-unanswerable questions).

**Task 5 — prompt_builder.py**
Files: `backend/app/domain/services/prompt_builder.py`
Done when: pure function per §15; unit tests confirm citation numbering matches injection order with no gaps.

**Task 6 — CitationService**
Files: `backend/app/domain/services/citation_service.py`
Done when: implements the validate/strip logic from §17; unit tests include the adversarial fabricated-citation-number case.

---

### Sprint 8 — Chat Service Orchestration + Conversation History

**Task 1 — HISTORY_MAX_TURNS / HISTORY_TOKEN_BUDGET constants**
Files: `backend/app/core/config.py`
Done when: both constants exist with a documented rationale comment; sourced from `Settings`, not hardcoded inline elsewhere.

**Task 2 — History trim logic**
Files: `backend/app/domain/services/chat_service.py`
Done when: given a history longer than budget, trims oldest-first before prompt assembly; unit test confirms trimming behavior at the boundary.

**Task 3 — ChatService: query rewrite step**
Files: same file
Done when: calls `LLMService.complete()` with history + latest turn to produce a standalone query; unit test with a fake LLM confirms the rewritten query is what's passed to retrieval.

**Task 4 — ChatService: full orchestration (rewrite → retrieve → prompt → generate → cite → persist)**
Files: same file
Done when: end-to-end method `handle_message(session_id, user, message) -> AsyncIterator[...]` wires every prior collaborator; unit test with all-fake interfaces covers the happy path and the below-threshold fallback path.

**Task 5 — Integration test: 3-turn follow-up conversation**
Files: `backend/tests/integration/test_chat_history.py`
Done when: passes per §16 acceptance criteria (turn 3's rewritten query correctly references turn 1's entity).

---

### Sprint 9 — Local Identity Provider + Security Trimming Wiring

**Task 1 — MockUser seed data + migration**
Files: `backend/app/providers/local/sqlite_models.py` (seed script or fixture)
Done when: `alice@finance` and `bob@hr` (per §8) exist in a fresh local DB with non-overlapping groups.

**Task 2 — MockIdentityProvider**
Files: `backend/app/providers/local/mock_identity_provider.py`
Done when: implements `dev_login(user_id) -> str` (JWT) and `validate_token(token) -> UserContext`; unit tests cover both.

**Task 3 — core/security.py: get_current_user dependency**
Files: `backend/app/core/security.py`
Done when: FastAPI `Depends(get_current_user)` validates the bearer/cookie token via the active `IdentityProvider` and returns `UserContext`; unauthenticated requests get 401.

**Task 4 — POST /api/v1/auth/dev-login route**
Files: `backend/app/api/v1/auth.py`
Done when: route works end to end; returns 404/disabled when `PROVIDER_IDENTITY=entra` (guard per §7).

**Task 5 — Require UserContext in RetrievalService.search() signature**
Files: `backend/app/domain/services/retrieval_service.py`
Done when: signature has no optional/default user param — verified by a static/type-check test that a call site omitting it fails to compile/type-check (§8 risk mitigation made concrete). `SearchService.search()` (Sprint 6) stays query-only/no-user, since it predates auth by design — this requirement applies to `RetrievalService`, its generation-aware successor.

**Task 6 — Governance integration test**
Files: `backend/tests/integration/test_security_trimming.py`
Done when: passes per §8 acceptance criteria — an `["HR"]`-tagged doc is retrievable by bob, absent (not just unc ited) from alice's retrieved set.

---

### Sprint 10 — FastAPI Chat Endpoint (SSE) + Backend E2E

**Task 1 — POST /api/v1/chat (SSE)**
Files: `backend/app/api/v1/chat.py`
Done when: streams `ChatService.handle_message()` output as SSE token events, ending with a `citations` event; requires `get_current_user`.

**Task 2 — Auth-before-stream ordering**
Files: same file
Done when: an invalid/missing token is rejected with 401 **before** the stream opens (explicit test — this was flagged as a risk in §7).

**Task 3 — GET /chat/sessions and /chat/sessions/{id}/messages**
Files: same file
Done when: both routes implemented against `ChatHistoryRepository`; route tests for each.

**Task 4 — Full backend E2E test**
Files: `backend/tests/integration/test_e2e_chat.py`
Done when: single test does dev-login → upload tagged doc → ask question → receives streamed, cited answer referencing the uploaded doc, for two different mock users with different expected results — this is the backend-only proof that Phases A–C are complete.

---

### Sprint 11 — Frontend Skeleton *(objective + tasks, detailed at sprint start)*
Objective: Next.js layout, typed API client (`lib/api-client.ts`, `lib/types.ts` mirroring backend Pydantic models), env config, base routing (`/`, `/admin`) with placeholder content.
Task titles: scaffold `lib/api-client.ts` typed wrapper · scaffold `lib/types.ts` · base `layout.tsx` + nav · placeholder chat/admin pages · frontend `.env` wiring to backend base URL.

### Sprint 12 — Frontend Auth
Objective: dev-login page, session cookie handling via `/api/auth` proxy, route guarding.
Task titles: `/api/auth/route.ts` proxy · dev-login UI (user picker) · session cookie read/write helpers · route guard middleware for `/admin` and chat.

### Sprint 13 — Frontend Chat UI
Objective: streaming chat against the real backend, citation rendering.
Task titles: `/api/chat/route.ts` SSE proxy (verify no buffering, per §5 risk) · `MessageList`/`MessageInput` components · SSE consumption hook · `CitationFooter` component · manual test of a full streamed, cited answer in the browser.

### Sprint 14 — Frontend Admin UI
Objective: upload (tag-gated), document table, audit log table.
Task titles: `UploadForm` with client-side tag-gating · `DocumentTable` with delete/reindex actions · `AuditLogTable` · Playwright smoke test of upload→list→reindex→delete.

### Sprint 15 — Testing Hardening
Objective: contract test suite parametrized over interface implementations; coverage pass across backend.
Task titles: `tests/contract/` ABC-conformance suite (run against every local provider) · fill unit-test gaps found by coverage report · Vitest component tests for tag-gating and citation rendering · Playwright full-flow test (login → upload → chat → cited answer).

### Sprint 16 — Local Dockerization (Local MVP checkpoint)
Objective: one-command local demo, no Azure account needed.
Task titles: `backend/Dockerfile` · `frontend/Dockerfile` · `docker-compose.yml` with persisted volumes · fresh-clone smoke test (§19 acceptance criteria) · short `docs/LOCAL_DEV.md` quickstart.

### Sprint 17 — Azure Infra as Code
Objective: Bicep modules for all 9 Azure services, parameterized per environment.
Task titles: one `.bicep` module per service (OpenAI, AI Search, Doc Intelligence, Blob, Cosmos DB, Container Apps, Static Web Apps, Key Vault, App Insights) · a top-level `main.bicep` wiring them · `az deployment` dry-run validation.

### Sprint 18 — Azure Providers Batch 1 (Storage, Parsing, OpenAI-Azure)
Objective: `AzureBlobStorageService`, `AzureDocumentIntelligenceService`, `AzureOpenAIEmbeddingService`, `AzureOpenAILLMService`.
Task titles: implement each against its ABC · contract tests (mocked Azure SDK responses) · one live smoke test per service against real provisioned resources.

### Sprint 19 — Azure Providers Batch 2 (AI Search)
Objective: `AzureAISearchService` with hybrid + semantic reranker + `SecurityFilter`→OData translation; threshold re-derivation.
Task titles: index schema definition · `index()`/`search()`/`delete_by_document()` implementation · OData filter translation matching Chroma's "any overlap" semantics (§14 risk) · `scripts/derive_threshold.py` run against real reranker scores · contract test parity check vs. local.

### Sprint 20 — Azure Providers Batch 3 (Cosmos DB, Entra ID)
Objective: `Cosmos*Repository` classes, `EntraIdIdentityProvider`.
Task titles: Cosmos container implementations for documents/chat/audit · `EntraIdIdentityProvider` JWKS validation + Graph groups fallback · governance integration test (§8) re-run against Entra tokens.

### Sprint 21 — Cutover
Objective: config-flip migration, local-vs-Azure parity validation.
Task titles: flip `PROVIDER_*` one at a time with smoke test after each · `scripts/migrate_local_to_azure.py` re-ingestion run · fixed test-question-set parity run (§20 acceptance criteria) · governance re-test with real Entra users.

### Sprint 22 — Deployment & Monitoring
Objective: Container Apps + Static Web Apps live, App Insights dashboard.
Task titles: CI/CD pipeline (build+push images, deploy Bicep) · Static Web Apps linked-API routing verification (§19 risk) · Key Vault-sourced secrets, no `.env` in prod · App Insights dashboard (volume/latency/error rate).

### Sprint 23 — Final Hardening & Demo
Objective: edge cases, demo script, stretch backlog.
Task titles: large-PDF and duplicate-upload edge case tests · unanswerable-question fallback re-verification on Azure · full demo script rehearsal (upload → ask → cited answer → follow-up → access-denied example → admin dashboard, per `docs/ARCHITECTURE.md` §7) · write up stretch-goal backlog (feedback logging, analytics dashboard, Teams/Slack bot, text-to-SQL connector) as future work, not built now.

---

## Process Reminder

This roadmap is the deliverable for now. **No code gets written until explicitly told "Start Sprint 1."** Each sprint is implemented in isolation, then execution stops for review — no jumping ahead to a later sprint's tasks even if they seem quick, and no writing code for a sprint that hasn't been explicitly started.
