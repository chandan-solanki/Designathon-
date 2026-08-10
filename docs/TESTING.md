# Testing

What is tested, how to run it, and the one known failure mode you will hit on a configured
machine.

---

## 1. Summary

| Suite | Location | Count | Network needed |
| --- | --- | --- | --- |
| Backend unit | `backend/tests/unit/` | 37 files, 307 tests | No |
| Backend integration | `backend/tests/integration/` | 10 files, 75 tests (73 run, 2 skipped) | No |
| Frontend unit | `frontend/__tests__/` | 12 files, 53 tests | No |
| End-to-end | `frontend/e2e/` | 10 files, 24 tests | Yes — full stack |

Backend total: **382 collected**. On a clean checkout (`.env` copied from `.env.example`) the suite
is green; on a machine with a populated `.env` ten `test_container.py` tests fail — see §5.

There is **no coverage tooling** configured on either side, and **no CI pipeline** (`.github/` does
not exist). `backend/tests/contract/` exists but is empty.

## 2. Running

```bash
# Backend — hermetic, no network, no running services
cd backend
uv run pytest                     # everything
uv run pytest tests/unit          # unit only
uv run pytest tests/integration   # integration only
uv run pytest -k security_trimming -v
uv run pytest tests/unit/test_chat_service.py::test_no_chunks_returns_fallback

# Frontend unit — hermetic
cd frontend
npm run test
npx vitest run __tests__/use-auth.test.tsx
npx vitest                        # watch mode

# End-to-end — requires the stack to be running
./dev.sh                          # from the repo root, in another terminal
cd frontend && npm run test:e2e
npx playwright test e2e/login.spec.ts
npx playwright test --headed --debug
```

pytest configuration is two lines in `pyproject.toml` — `testpaths = ["tests"]` and
`asyncio_mode = "auto"` (so `async def` tests need no decorator). No markers, no `addopts`.

## 3. Backend unit tests

37 files covering every provider, every domain service and the cross-cutting layer. Highlights:

| Area | Files |
| --- | --- |
| Domain services | `test_chat_service.py` (27), `test_search_service.py` (8), `test_ingestion_service.py` (7), `test_chunking_service.py` (6), `test_prompt_builder.py` (16), `test_citation_builder.py` (8), `test_security_filter_builder.py` (3) |
| Local providers | Chroma, local PDF parser, filesystem storage, Ollama embedding/LLM, OpenAI embedding, three SQLite repositories, mock identity |
| Azure providers | AI Search, Blob Storage, Document Intelligence, Azure OpenAI embedding/LLM, three Cosmos repositories, Entra identity |
| Composition | `test_container.py` (31) — one case per switch, plus `ConfigurationError` cases |
| Cross-cutting | `test_error_handlers.py`, `test_request_context_middleware.py`, `test_retry.py`, `test_embedding_cache.py`, `test_domain_exceptions.py` |
| Architecture | `test_domain_import_boundary.py` |

Two of those deserve individual mention.

**`test_domain_import_boundary.py`** asserts that `app/domain` imports nothing outside the standard
library except an explicit allowlist (`ALLOWED_THIRD_PARTY = {"pydantic", "tiktoken"}`). It is a
single test that prevents the whole architecture from eroding — the moment someone imports an Azure
SDK into a domain service, it fails.

**`test_error_handlers.py`** is regression coverage for a real production-class bug. The handler
reused another response's headers, including a `content-length` computed for a smaller body. The
mismatch corrupted HTTP framing and made every 401 hang behind the Next.js proxy. `httpx`'s
`ASGITransport` — used by the integration suite — replays ASGI messages in memory and does not
validate content-length against the actual body, so **no integration test could have caught it**.
These tests assert the invariant directly, at the response object level. Worth remembering when
deciding what a test layer can and cannot prove.

Azure provider tests use in-memory fakes of the SDK clients — `tests/support/fake_cosmos.py`
implements `CosmosClient`/`DatabaseProxy`/`ContainerProxy` with genuinely partition-key-scoped
storage, so a wrong-partition lookup fails the way it would against real Cosmos.

## 4. Backend integration tests

Real HTTP semantics through `httpx.ASGITransport` — no live server, no network.

`tests/integration/conftest.py` builds a real `ProviderContainer` of local providers rooted at
pytest's `tmp_path`, bypassing `.env` entirely:

```python
ProviderContainer(
    storage=LocalFilesystemStorageService(base_dir=tmp_path / "uploads"),
    parser=LocalPdfParserService(),
    embedding=FakeEmbeddingService(),                       # deterministic, offline
    vector_search=ChromaVectorSearchService(persist_dir=tmp_path / "chroma"),
    llm=FakeLLMService(),                                   # deterministic, offline
    identity=MockIdentityProvider(jwt_secret=TEST_JWT_SECRET),
    chat_history=SqliteChatHistoryRepository(sessionmaker),
    doc_metadata=SqliteDocumentMetadataRepository(sessionmaker),
    audit_log=SqliteAuditLogRepository(sessionmaker),
)
```

Injected with a single override:

```python
app.dependency_overrides[get_container] = lambda: test_container
```

Real Chroma, real SQLite, real routing, real auth — only the two network-dependent providers are
faked. `FakeLLMService` distinguishes a rewrite call from an answer call by inspecting the system
prompt, and returns `f"Grounded answer to: {question} [1]"` so a genuine in-range citation marker
always exists.

| File | Covers |
| --- | --- |
| `test_documents_api.py` (16) | Upload PDF and DOCX → indexed, 422 without ACL tags, list, delete |
| `test_chat_api.py` (21) | SSE route: grounded answer, citations, empty-corpus fallback, 422 |
| `test_security_trimming.py` (7) | ACL trimming across HR / Finance / Employee personas |
| `test_auth_api.py` (8) | Dev-login, per-persona groups, unknown user, unauthenticated access |
| `test_search_api.py` (6) | Matching query, top-k override, empty corpus |
| `test_chat_history.py` (3) | Follow-up rewritten into a standalone query before retrieval |
| `test_error_handling.py` (6) | Envelope shape, request-ID header, inbound ID echo |
| `test_admin_api.py` (4) | Audit log: empty, ordering, user filter |
| `test_ingestion_pipeline.py` (1 + 2 skipped) | Scanned PDF → failed; text documents → indexed |
| `test_e2e_chat.py` (1) | Full stack: real dev-login route, two users get different grounded results |

The two skips need a real `OPENAI_API_KEY` and exercise the live OpenAI embedding API.

`test_security_trimming.py` is the most important file in the suite — it is the executable
statement of the product's central promise.

## 5. The ten `test_container.py` failures

**Symptom**

```
FAILED tests/unit/test_container.py::test_storage_provider_raises_configuration_error_when_azure_settings_missing
FAILED tests/unit/test_container.py::test_build_container_resolves_every_field
… 10 failed, 370 passed, 2 skipped
```

**Cause.** `Settings` hardcodes its source:

```python
model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
```

pydantic-settings therefore reads the real `backend/.env` for anything a test does not explicitly
override. On a machine configured for Azure, that file supplies `PROVIDER_*=azure` and populated
`AZURE_*` values, so:

- Four tests asserting local providers resolve get Azure ones instead.
- Six tests asserting `ConfigurationError` when Azure settings are missing fail with
  `DID NOT RAISE`, because the settings are not missing.

**This is a test-isolation defect, not a product bug.** On a clean checkout with `.env` copied from
`.env.example` the suite is green. Verified: forcing the `PROVIDER_*` values back to local on the
command line drops the failures from 10 to 6, and the remaining 6 are the ones needing genuinely
blank Azure credentials.

**Workarounds**

```bash
# Run against the example configuration
cp .env .env.backup && cp .env.example .env && uv run pytest; mv .env.backup .env

# Or skip the affected file
uv run pytest --ignore=tests/unit/test_container.py
```

**Fix** (not applied — it is a code change): give `Settings` an injectable env-file source, or have
the tests construct `Settings` with `_env_file=None`.

## 6. Frontend unit tests

Vitest + jsdom + Testing Library. Config is `vitest.config.mts` (note the extension — there is no
`vite.config.ts`); `vitest.setup.ts` polyfills `ResizeObserver` and `matchMedia`, which base-ui
popups and next-themes need.

| File | Covers |
| --- | --- |
| `use-auth.test.tsx` (5) | Restore valid session, discard expired, auto-logout at exp, logout clears all three keys |
| `login-page.test.tsx` (5) | Hybrid layout, disabled Microsoft button, demo login → dashboard, backend error surfaced |
| `login-page-microsoft-configured.test.tsx` (4) | Configured tenant: enabled button, MSAL login stores the token, popup-blocked and cancel messages |
| `login-page-dev-disabled.test.tsx` (1) | `NEXT_PUBLIC_ENABLE_DEV_LOGIN=false` hides Developer Login |
| `markdown-renderer.test.tsx` (6) | GFM, in-range `[n]` → anchors, out-of-range left as text, no linkify in code, streaming attribute |
| `citation-footer.test.tsx` (3) | Empty render, same-document grouping, collapse threshold |
| `conversation-overlay.test.ts` (9) | Rename, pin ordering, hide, fork, per-user scoping |
| `search-history.test.ts` (5) | Newest-first, dedupe, blank ignored, save/unsave, per-user scoping |
| `conversation-export.test.ts` (3) | Markdown and JSON export shape |
| `error-utils.test.ts` (8) | axios and MSAL error classification |
| `settings-page.test.tsx` (3) | Compact-mode persistence, theme, shortcut list |
| `smoke.test.tsx` (1) | Primitive renders |

Env-dependent modules (`lib/auth-mode.ts` resolves at import) are tested with
`vi.stubEnv` + `vi.resetModules()` + dynamic import — which is why the login page has three separate
test files rather than one.

## 7. End-to-end tests

Playwright, Chromium via the installed Chrome channel, serial (`workers: 1`), `baseURL`
`http://localhost:3000`, 45 s default timeout with 150 s for the chat, export and sessions specs
(a real local LLM can take a while).

```ts
webServer: { command: "npm run dev", url: "http://localhost:3000", reuseExistingServer: true }
```

**Playwright starts only the frontend.** The backend, Ollama and Chroma must already be running —
`./dev.sh` from the repo root. These tests are not hermetic: they hit a real model and a real vector
store.

| Spec | Tests |
| --- | --- |
| `login.spec.ts` | 7 — redirect, disabled Microsoft button, personas and groups, login, sign-out, dark mode, mobile |
| `chat.spec.ts` | 2 — streaming with typing indicator, markdown and citations; copy/regenerate actions |
| `sessions.spec.ts` | 3 — new conversation appears and is searchable; rename/pin/delete; duplicate |
| `documents.spec.ts` | 2 — upload then delete; client-side file-type validation |
| `search.spec.ts` | 2 — scored highlighted results with document filter; expand/collapse |
| `settings.spec.ts` | 2 — theme and font size persist; compact mode attribute |
| `keyboard-shortcuts.spec.ts` | 2 — Ctrl+K palette; Ctrl+/ focuses the chat input |
| `responsive.spec.ts` | 2 — desktop sidebar; mobile drawer |
| `dark-mode.spec.ts` | 1 — theme class flips and survives reload |
| `export.spec.ts` | 1 — Markdown and JSON downloads |

`e2e/utils.ts` provides `loginAsAdmin(page)` and `SAMPLE_PDF_PATH`.

**Three specs depend on ingested content** — the two `search.spec.ts` tests and the citations
assertion in `chat.spec.ts` require `sample_docs/it_security_policy.pdf` to be uploaded and indexed
in the running environment. Against an empty knowledge base they fail on "no results" and "no
Sources footer". Upload the sample document first, or accept those three failures.

## 8. Fixtures

`sample_docs/` holds three documents chosen to exercise different paths:

| File | Exercises |
| --- | --- |
| `it_security_policy.pdf` | Text PDF; the primary e2e fixture and the target of "password policy" queries |
| `onboarding_checklist_scanned.pdf` | Scanned PDF with no text layer → the `failed` ingestion path |
| `remote_work_policy.docx` | Word document with real heading styles → heading-aware chunking |

## 9. Writing tests

**A domain service** — construct it with fakes, since every dependency is an interface:

```python
service = SearchService(embedding=FakeEmbedding(), vector_search=FakeVectorSearch(),
                        default_top_k=5, no_match_threshold=0.5)
results = await service.search("query", groups=["HR"])
```

**A provider** — fake the SDK client, never the network. Follow `test_azure_blob_storage.py`.

**An endpoint** — add to `tests/integration/`, use the `async_client` fixture (already
authenticated as `admin@example.com`) and `login_headers("hr@example.com")` for other personas.

**A React component** — Testing Library, query by role or accessible name rather than test IDs.

**A user flow** — Playwright, with `loginAsAdmin(page)`. Prefer role-based locators; watch for
strict-mode violations when text appears in more than one element.

## 10. Gaps

- **No coverage measurement** on either side.
- **No CI.** Every check is manual.
- **No contract tests** — `tests/contract/` is an empty package.
- **No load or performance tests.**
- **No accessibility assertions** (axe or equivalent) in the e2e suite.
- **Only Chromium** is exercised; no Firefox or WebKit project.
- **E2E is not hermetic** and depends on ingested content, as noted in §7.
