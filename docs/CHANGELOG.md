# Changelog

Notable changes per sprint. Format follows [Keep a Changelog](https://keepachangelog.com/);
versions are sprint numbers, since the project has no release tags.

Dates for sprints 1–14 are the commit dates. Sprints 15–18 are complete in the working tree but not
yet committed.

---

## [Sprint 18] — Documentation & project packaging

### Added
- A 23-document documentation set under `docs/`, covering architecture, API reference, all three
  pipelines, security, authentication, database design, backend and frontend guides, testing,
  Azure setup, deployment, troubleshooting, performance, user guide, roadmap and FAQ.
- Six diagrams in `docs/diagrams/` as draw.io sources with PNG exports: architecture,
  chat sequence, upload sequence, authentication sequence, database ER, provider abstraction.
- A demo script with minute-by-minute timing and anticipated questions.

### Changed
- `docs/ARCHITECTURE.md` replaced. The previous version described a pre-implementation plan (RAG
  logic in Next.js Route Handlers, Azure-first, FastAPI limited to `/ingest` and `/admin`) that the
  build deliberately inverted. The original plan remains at `so-i-want-to-ticklish-bunny.md`.
- Root `README.md` replaced — it was a 114-byte stub.

### Documented (not fixed — these are code changes)
- The audit-log endpoint is not restricted to administrators.
- Document endpoints do not enforce ACL tags.
- Ten `test_container.py` failures caused by `Settings` reading the real `.env` under pytest.
- `PROVIDER_LLM=openai` resolves to an unimplemented service.
- Application Insights is accepted as configuration but nothing is instrumented.

---

## [Sprint 17] — UI motion pass

### Added
- Shared motion vocabulary in `lib/motion.ts` (`EASE_OUT`, `DURATION`, stagger variants).
- `LazyMotion` with `domMax` plus `MotionConfig reducedMotion="user"` in the provider stack, so
  every motion component honours `prefers-reduced-motion` automatically.
- Global `@media (prefers-reduced-motion: reduce)` rule covering CSS-driven animation.
- `lib/streaming-status.ts` — a `useSyncExternalStore` flag so page transitions can be suppressed
  while a chat answer is revealing.
- Entrance animations: staggered dashboard cards, search results and table rows; mount-only slide
  for chat message bubbles; skeleton shimmer; toast progress bar; upload success and failure
  animation.
- `layoutId` shared-element highlights for the nav sidebar and command palette selection.

### Changed
- Button hover, tap and disabled transitions tuned to 120 ms.
- Dropdown and dialog CSS animations tuned (100 → 120 ms, 95% → 98% scale, dialogs gained a
  translateY entrance). Deliberately kept as CSS rather than converted to framer-motion, because
  base-ui already handles exit-before-unmount correctly.
- Page transition duration raised to 200 ms.
- Chat header provider badge corrected to reflect the active stack.

### Fixed
- Message bubble entrance no longer replays on each streaming tick (`initial` is captured once at
  mount).

---

## [Sprint 16] — Hybrid authentication

### Added
- Microsoft Entra sign-in via MSAL (`@azure/msal-browser`, `@azure/msal-react`).
- `lib/auth-mode.ts` — `NEXT_PUBLIC_AUTH_MODE` (`mock` | `entra` | `hybrid`) and
  `NEXT_PUBLIC_ENABLE_DEV_LOGIN`.
- `lib/msal-config.ts`, `services/microsoft-auth-service.ts`, `lib/jwt.ts`.
- Redesigned login page: Enterprise Login section with a "Recommended for Production" badge, an OR
  divider, and a Developer Login persona picker.
- Session restore, silent token refresh for Microsoft sessions (5 minutes before expiry), and
  auto-logout at expiry for developer sessions.
- MSAL error classification: popup blocked, user cancelled, network failure.
- Tests: `use-auth.test.tsx`, three login-page suites, `error-utils.test.ts`.

### Changed
- `lib/auth-storage.ts` now records the auth method alongside the token and user.
- Playwright login specs updated for the new persona dropdown.

### Notes
- The application stores and sends the **ID token**, not the access token. The backend validates
  `audience = AZURE_CLIENT_ID`, and only the ID token carries that audience; the `User.Read` access
  token is audienced for Microsoft Graph and would be rejected.
- Developer Login is retained deliberately. The shared training tenant this was built against does
  not permit creating internal users or assigning custom security groups, which makes it impossible
  to demonstrate security trimming with real accounts.

---

## [Sprint 15] — Azure providers

### Added
- `AzureBlobStorageService`, `AzureDocumentIntelligenceService` (prebuilt-layout, with heading roles
  and page-furniture skipping), `AzureOpenAIEmbeddingService`, `AzureOpenAILLMService`,
  `AzureAISearchService`, `CosmosDocumentRepository`, `CosmosChatHistoryRepository`,
  `CosmosAuditLogRepository`, `EntraIdentityProvider`.
- `LazyCosmosContainer` — creates the database and containers on first use, so a freshly
  provisioned empty account works with no manual setup.
- `app/core/keyvault.py` — optional Key Vault secret loading into the process environment before
  `Settings` is read.
- New domain exceptions `StorageProviderError` and `DocumentIntelligenceError`.
- Nine Azure/Cosmos/Entra unit test files, plus `tests/support/fake_cosmos.py` with genuinely
  partition-key-scoped storage.

### Changed
- `build_container()` resolves every port to a local or Azure adapter. Azure branches raise
  `ConfigurationError` — not `NotImplementedError` — naming the exact missing variables.
- `Settings` gained the `AZURE_*` and `AZURE_KEY_VAULT_URL` fields.

### Notes
- `AzureAISearchService` provisions searchable fields and a semantic configuration, but queries are
  pure vector kNN — `VectorSearchService.search()` receives only an embedding, never the query text.
- `COSMOS_DB_CONNECTION_STRING` / `COSMOS_DB_DATABASE_NAME` are retained in `.env.example` for
  compatibility but are not read; the repositories use the endpoint + key pair.

---

## [Sprint 14] — Production quality *(2026-08-05, `5ac0288`)*

### Added
- `RequestContextMiddleware` — request-ID generation, inbound `X-Request-ID` echo, and one
  structured access-log line per request. Implemented as raw ASGI, not `BaseHTTPMiddleware`,
  specifically so SSE is not buffered.
- Centralized exception handling with a single JSON envelope
  (`error`, `message`, `detail`, `request_id`) and a documented status mapping.
- JSON log formatter and `configure_logging()`.
- Upload validation: extension allow-list, path-separator rejection, 50 MB limit, mandatory ACL
  tags.
- Retry helper with exponential backoff, applied to the Ollama providers (3 attempts).
- `test_domain_import_boundary.py`, asserting `app/domain` imports nothing outside the standard
  library except an explicit allowlist (`pydantic`, `tiktoken`).

### Changed
- Routers raise domain exceptions instead of constructing `HTTPException` for conditions that have
  one.

---

## [Sprint 13] — Frontend feature completion *(2026-08-05, `a61f866`)*

### Added
- Client-side conversation management: rename, pin, hide and duplicate
  (`lib/conversation-overlay.ts`), with per-user scoping so several personas on one browser stay
  separate.
- Conversation export to Markdown, JSON and print-to-PDF.
- Search history — recent (capped at 15, deduped) and saved.
- Search result post-filters by document and page, plus re-sorting.
- Dashboard analytics: 14-day activity and search-volume charts, top queries, most active users,
  storage usage.
- Settings page: theme, font size, compact mode, chat width, streaming speed, shortcut reference.
- Command palette (Ctrl/Cmd+K) and Ctrl+/ to focus the chat input.
- Conditional virtualization of the conversation list above 40 rows.
- Code splitting for the markdown renderer and both dashboard charts.

### Notes
- Rename, pin, delete, duplicate, search history and settings are **browser-local**; no backend
  endpoints exist for them, and the UI says so where a user could be misled.

---

## [Sprint 12] — Frontend polish *(2026-08-04, `02f3d30`)*

### Added
- Loading skeletons per route, empty states, error states with retry.
- Responsive layout with a mobile drawer.
- Dark mode via next-themes.
- Accessibility: skip link, `aria-live` chat phase announcements, focus-visible rings, labelled
  icon-only controls.

---

## [Sprint 11] — Frontend *(2026-08-04, `fadd2ab`)*

### Added
- Chat with SSE streaming, markdown rendering, inline citation anchors and a Sources footer.
- Search Explorer with scores and term highlighting.
- Documents management: upload dialog, table with sort/filter/pagination, detail sheet, bulk
  actions.
- Dashboard, audit log and login pages.
- React Query data layer, axios client with token attachment and global 401 handling.

---

## [Sprint 10] — SSE streaming and chat session APIs *(2026-08-04, `79d9344`)*

### Added
- `POST /api/v1/chat` as `text/event-stream` with `token` and terminal `citations` events.
- `GET /api/v1/chat/sessions` and `GET /api/v1/chat/sessions/{id}/messages`, with ownership checks.

### Changed
- The chat response is generated in full, then replayed in 40-character slices — a deliberate trade
  so citations are derived from the completed answer.

---

## [Sprint 9] — Authentication and security trimming *(2026-08-03, `7c0562c`)*

### Added
- `MockIdentityProvider` with four seeded personas and HS256 tokens (8-hour TTL).
- `get_current_user()` dependency on every non-public route.
- `security_filter_builder.build_filter()` and `SecurityFilter`.
- ACL enforcement inside the vector search adapters, with `top_k` counted after filtering.
- `test_security_trimming.py`.

### Changed
- `groups` became a **required** parameter on `SearchService.search()` and
  `VectorSearchService.search()`. There is no unfiltered code path.

---

## [Sprint 8] — History-aware conversational RAG *(2026-08-03, `62dc8be`)*

### Added
- Standalone query rewriting for follow-up questions, using a separate prompt containing no
  retrieved context.
- Token-budget history trimming with tiktoken, on top of the turn-count cap.

### Notes
- Only retrieval uses the rewritten query. History, the answer prompt, the persisted transcript and
  the session title all keep the user's original wording. Rewriting is best-effort: any failure
  falls back to the original message.

---

## [Sprint 7] — Offline RAG chat *(2026-08-02, `6434cc9`)*

### Added
- `OllamaLLMService`, `PromptBuilder`, `citation_builder`, `ChatService`.
- Conversation history persistence.
- The grounding contract: answer only from numbered context, cite every claim with `[n]`, and reply
  with a fixed sentence when the answer is absent.

### Notes
- When retrieval returns no chunks, the model is **not called** — the fixed no-answer response is
  the only possible answer.
- Citations are built only from `[n]` markers the answer actually contains.

---

## [Sprint 6] — Semantic retrieval *(2026-08-01, `ddd41a7`)*

### Added
- `SearchService` and `POST /api/v1/search`.
- Relevance threshold (`RETRIEVAL_NO_MATCH_THRESHOLD`), which makes "no relevant content" an
  ordinary empty list rather than a special case.

---

## [Sprint 5] — Persistence and documents API *(2026-08-01, `ef2a9f4`)*

### Added
- `SqliteDocumentMetadataRepository`, `SqliteChatHistoryRepository`, `SqliteAuditLogRepository`.
- Documents API: upload, list, get, delete, reindex.
- Audit logging for document actions.
- Synchronous SQLite schema bootstrap (`create_all_sync`), safe to call from a running event loop.

---

## [Sprint 4] — Embedding, vector search and ingestion *(2026-07-31, `3f19fb5`)*

### Added
- `OpenAIEmbeddingService`, `OllamaEmbeddingService`, `ChromaVectorSearchService`.
- `ChunkingService` — 650-token windows, 100-token overlap, section-aware splitting.
- `IngestionService` and the document status state machine.
- Embedding cache.

---

## [Sprint 3] — Local document processing *(2026-07-31, `a2e4471`)*

### Added
- `LocalFilesystemStorageService` with path-traversal rejection.
- `LocalPdfParserService` (pypdf + python-docx), with Word heading styles mapped to heading blocks.
- `ParsedDocument` / `ParsedTextBlock`, with `has_extractable_text` as an explicit field so an empty
  document and a scan needing OCR are never confused.

---

## [Sprint 2] — Core architecture *(2026-07-31, `e271d81`)*

### Added
- Domain models, the nine interfaces, `ProviderContainer` and `build_container()`.
- `Settings` with `Literal`-typed provider switches, so an invalid value fails at startup.
- FastAPI app factory and the health endpoint.

### Notes
- `create_app()` catches `ConfigurationError` so a misconfigured app still starts and reports the
  reason through `/health`, rather than crash-looping.

---

## [Sprint 1] — Scaffolding *(2026-07-31)*

### Added
- uv-managed backend with ruff, mypy and pytest (`27b3d1a` … `d872481`).
- Next.js 15 + Tailwind + shadcn frontend with Vitest (`ccc16ec`, `bca6edf`).
- `.env.example` for both services (`e2efd3f`).
- Sample documents for pipeline testing (`3b2c94d`): a text PDF, a scanned PDF and a DOCX with
  heading styles.
