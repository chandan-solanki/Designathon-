# Roadmap

Sprint-by-sprint history and what remains.

> Supersedes `docs/IMPLEMENTATION_ROADMAP.md`, which was written mid-project and marks sprints 13–17
> as outstanding when they are complete. This document reflects the code as it stands.

---

## 1. The design inversion

The original plan (`so-i-want-to-ticklish-bunny.md`, repo root) was Azure-first: provision Azure
resources on day one, put chat and auth in Next.js Route Handlers calling Azure SDKs directly, and
limit FastAPI to `/ingest` and `/admin`.

**The build inverted that**, and this is the most important thing to understand about the project's
history:

| Planned | Built |
| --- | --- |
| Azure-first from day one | Local-first, with a `PROVIDER_*` abstraction; Azure adapters added in Sprint 15 |
| Azure OpenAI for generation | Ollama `qwen2.5:3b` by default; Azure OpenAI as an adapter |
| Azure AI Search as the vector store | Chroma by default; Azure AI Search as an adapter |
| Document Intelligence for parsing | pypdf + python-docx by default; Document Intelligence as an adapter |
| Cosmos DB for metadata | SQLite by default; Cosmos as an adapter |
| Entra ID for auth | Mock identity provider by default; Entra as an adapter |
| Chat and auth in Next.js, calling Azure directly | All logic in FastAPI; Next.js is a pure proxy |

Two reasons drove it. **Development speed** — every feature could be built and tested offline with
no cloud dependency, quota or cost. And **one authorization path** — putting retrieval in Next.js
would have meant two implementations of security trimming, in two languages, to keep in sync.

The plan's *conventions* survived intact: inline `[n]` citations with a sources footer, answer only
from retrieved context, ~500–800 token chunks with ~100 overlap, mandatory security trimming with no
user-less query path, and async FastAPI throughout.

## 2. Completed sprints

| Sprint | Delivered |
| --- | --- |
| **1** | Repository scaffolding: uv-managed backend, ruff/mypy/pytest, Next.js 15 + Tailwind + shadcn, Vitest, `.env.example` files, sample documents |
| **2** | Core architecture: domain models, the nine interfaces, `ProviderContainer`, `Settings`, FastAPI app factory, health endpoint |
| **3** | Local document processing: filesystem storage, pypdf/python-docx parser, `ParsedDocument` model |
| **4** | Embedding and vector search: OpenAI and Ollama embedding adapters, Chroma, `ChunkingService`, `IngestionService` |
| **5** | Persistence and documents API: three SQLite repositories, upload/list/get/delete/reindex, audit logging |
| **6** | Retrieval: `SearchService`, `security_filter_builder`, `POST /search`, relevance threshold |
| **7** | Chat: Ollama LLM adapter, `PromptBuilder`, `citation_builder`, `ChatService`, conversation history |
| **8** | History-aware RAG: standalone query rewriting for retrieval only, token-budget trimming |
| **9** | Authentication and security trimming: `MockIdentityProvider`, HS256 JWTs, `get_current_user`, ACL enforcement inside the vector search adapters, `test_security_trimming.py` |
| **10** | SSE streaming and chat session APIs: `token`/`citations` events, session and message listing with ownership checks |
| **11** | Frontend: chat with streaming and citations, search, documents, dashboard, audit log, login |
| **12** | Frontend polish: loading and error states, empty states, responsive layout, dark mode, accessibility |
| **13** | Conversation management (client-side rename/pin/delete/duplicate), exports, advanced search filters, dashboard analytics, settings, virtualization and code splitting |
| **14** | Production quality: request tracing with `x-request-id`, structured JSON logging, centralized error envelope, upload validation, retry with backoff |
| **15** | Azure providers: Blob Storage, Document Intelligence, Azure OpenAI (embedding + chat), AI Search, three Cosmos repositories, Entra identity, Key Vault loading |
| **16** | Hybrid authentication: MSAL integration, `NEXT_PUBLIC_AUTH_MODE`, ID-token handling, session restore and refresh, redesigned login page |
| **17** | UI motion pass: page transitions, list stagger, micro-interactions, reduced-motion support, `LazyMotion` |
| **18** | This documentation set, plus diagrams |

Sprints 1–14 are committed (21 commits, 2026-07-31 → 2026-08-05). Sprints 15–18 exist in the
working tree.

## 3. What works today

- Full RAG pipeline: upload → parse → chunk → embed → index → retrieve → generate → cite.
- Security-trimmed retrieval enforced inside the vector store, with end-to-end tests across four
  personas.
- Conversational follow-ups with query rewriting.
- Two complete provider sets — offline local and Azure — swapped by configuration alone.
- Two authentication methods behind one interface.
- Document management with live status and reindexing.
- Audit logging of every search and chat turn, including retrieved chunk IDs.
- 382 backend tests, 53 frontend unit tests, 24 Playwright specs.

## 4. Known gaps

### Blocking for production

1. **The audit log is not restricted to administrators.** `GET /api/v1/admin/audit-log` requires
   authentication only. Any authenticated user can read every user's queries and answer snippets.
   No `require_admin` dependency exists. *(SECURITY.md §7.1)*
2. **Document endpoints do not enforce ACLs.** List, get, delete and reindex check authentication
   but never compare the caller's groups to `Document.acl_tags`. Any authenticated user can
   enumerate all document metadata and **delete or reindex any document**.
   `UnauthorizedDocumentAccessError` is defined and mapped to 403 but never raised.
   *(SECURITY.md §7.2)*
3. **No infrastructure-as-code and no deployment.** `infra/` and `scripts/` contain only
   `.gitkeep`. No Dockerfile, no CI. The application has never been deployed.

### Significant

4. **No rate limiting** anywhere.
5. **Application Insights is not instrumented** — the connection string is accepted but no telemetry
   SDK is installed.
6. **`PROVIDER_LLM=openai` is unimplemented** and resolves to a service that raises.
7. **Hybrid search is not enabled.** The Azure index is provisioned with searchable fields and a
   semantic configuration, but queries are pure vector kNN because
   `VectorSearchService.search()` receives only an embedding, not the query text. Enabling it means
   widening the interface. *(SEARCH_PIPELINE.md §7)*
8. **Ingestion is synchronous**, which is the main scaling limit.
9. **No database migrations.** `create_all` never alters existing tables.
10. **Ten test failures on a configured machine**, caused by `Settings` hardcoding `env_file=".env"`
    so pytest reads the real `.env`. A test-isolation defect, not a product bug.
    *(TESTING.md §5)*

### Smaller

11. Conversation rename/pin/delete/duplicate, search history and UI settings are browser-local; no
    server endpoints exist.
12. No content-hash deduplication — the same file can be stored twice.
13. No audit-log retention policy; it grows without bound.
14. `RETRIEVAL_NO_MATCH_THRESHOLD` is tuned for Chroma and needs retuning for Azure AI Search.
15. No coverage measurement on either side.
16. The upload dialog accepts image extensions the backend rejects with a 422.
17. `dev.sh` hardcodes port 8000 and is Git-Bash-specific.

## 5. Suggested next sprints

**Sprint 19 — Close the authorization gaps.** Add `require_admin` and apply it to the admin router;
filter `DocumentMetadataRepository.list()` by caller groups (the parameter already exists and no
caller passes it); raise `UnauthorizedDocumentAccessError` from get/delete/reindex on no overlap;
restrict mutation to administrators. Add integration tests per persona per endpoint. Fix the
`Settings` env-file isolation defect at the same time. *This is the highest-value work remaining —
items 1, 2 and 10 together.*

**Sprint 20 — Deployment.** Dockerfile for the backend; Bicep or Terraform in `infra/` for the seven
Azure resources; a GitHub Actions workflow running lint, type-check and tests; deploy to Container
Apps and Static Web Apps; verify SSE is not buffered end to end.

**Sprint 21 — Operational readiness.** Instrument OpenTelemetry against Application Insights; add
rate limiting; add security headers and a CSP; add a Cosmos TTL on `audit_log`; add Alembic
migrations.

**Sprint 22 — Retrieval quality.** Widen `VectorSearchService.search()` to carry the query text;
enable hybrid search and the semantic reranker on Azure; retune the threshold against real traffic;
evaluate retrieval quality against a labelled question set.

**Sprint 23 — Ingestion at scale.** Move `_run_pipeline` behind a queue with a job-status endpoint;
add content-hash deduplication; support incremental reindexing.

## 6. Longer-term ideas

Not scoped, in rough order of likely value:

- **Feedback on answers** (thumbs up/down with the retrieved chunk IDs) — the foundation for
  measuring retrieval quality, and the audit log already stores what would be needed to join
  against.
- **Server-side conversation management**, replacing the localStorage overlay.
- **Multi-turn citation highlighting** — deep-link a citation to the exact span in the source
  document.
- **Document versioning**, so a policy update supersedes rather than duplicates.
- **Per-document analytics** — which documents actually answer questions, and which are never
  retrieved.
- **Admin UI for ACL tag management**, including bulk retagging.
- **Evaluation harness** — a labelled question set scored on retrieval precision and answer
  groundedness, run in CI.

Explicitly out of scope, as recorded during the build: Docker/Kubernetes orchestration beyond a
single container, and multi-tenancy.
