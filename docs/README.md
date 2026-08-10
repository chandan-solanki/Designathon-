# Enterprise RAG Knowledge Assistant

An enterprise Retrieval-Augmented Generation platform. It ingests organizational documents,
indexes them as embedded chunks, and lets employees ask questions in a conversational UI —
returning answers that are grounded in, and cited from, **only the documents that person is
allowed to see**.

The system runs in two modes from the same codebase: **fully offline** on a laptop (Ollama,
Chroma, SQLite, mock identity) and **fully on Azure** (Azure OpenAI, AI Search, Blob Storage,
Document Intelligence, Cosmos DB, Entra ID). Switching between them is configuration only —
no code changes.

---

## Documentation index

| Document | What it covers |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Clean Architecture layers, provider pattern, DI, every major service |
| [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) | High-level design: frontend, backend, Azure services, cross-cutting concerns |
| [API_REFERENCE.md](API_REFERENCE.md) | Every endpoint: request, response, validation, errors, examples |
| [AUTHENTICATION.md](AUTHENTICATION.md) | Developer login, Microsoft/MSAL login, JWT validation, UserContext, group claims |
| [SECURITY.md](SECURITY.md) | Security trimming, ACLs, audit logging, data protection, **known gaps** |
| [DATABASE_DESIGN.md](DATABASE_DESIGN.md) | SQLite schema, Cosmos containers and partition keys, ER diagram |
| [DOCUMENT_PIPELINE.md](DOCUMENT_PIPELINE.md) | Upload → storage → parse → chunk → embed → index |
| [SEARCH_PIPELINE.md](SEARCH_PIPELINE.md) | Query → embedding → security filter → ranked chunks |
| [CHAT_PIPELINE.md](CHAT_PIPELINE.md) | History, query rewriting, prompt construction, citations, SSE |
| [BACKEND_GUIDE.md](BACKEND_GUIDE.md) | FastAPI app structure, DI, repositories, services, interfaces, providers |
| [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md) | App Router, auth context, React Query, axios, motion, theming, state |
| [TESTING.md](TESTING.md) | Unit, integration and Playwright suites; how to run them; known failures |
| [AZURE_SETUP.md](AZURE_SETUP.md) | Provisioning each Azure service and the settings it maps to |
| [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) | Local setup, running, and what production deployment would require |
| [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md) | Project layout, adding a provider/endpoint/page, coding standards |
| [USER_GUIDE.md](USER_GUIDE.md) | End-user walkthrough of every screen |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | Symptom → cause → fix for the failure modes that actually occur |
| [PERFORMANCE.md](PERFORMANCE.md) | Embedding cache, streaming, virtualization, chunking, retrieval cost |
| [ROADMAP.md](ROADMAP.md) | Sprint-by-sprint history and what remains |
| [CHANGELOG.md](CHANGELOG.md) | Released changes per sprint |
| [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | Minute-by-minute 10-minute demo with Q&A preparation |
| [DEMO_SCRIPT_FULL.md](DEMO_SCRIPT_FULL.md) | The same demo written out word for word, with exact queries and a cue card |
| [FAQ.md](FAQ.md) | Design-decision rationale |

Diagrams (draw.io sources plus PNG exports) live in [diagrams/](diagrams/).

---

## Problem statement

Organizational knowledge is spread across policy PDFs, Word documents and scanned files. Search
over them is keyword-based and returns documents, not answers. Two problems follow:

1. **Answers are not trustworthy.** A general-purpose LLM asked about company policy will
   confidently produce plausible text that is not in any document.
2. **Access control is usually bolted on afterwards.** A naive RAG system embeds every document
   into one index, so any question can surface any document — including HR or Finance material
   the asker is not entitled to read.

## Solution

- Every answer is generated **only** from retrieved excerpts, with inline `[1]`, `[2]` markers
  mapped to a Sources footer. When retrieval finds nothing relevant, the system returns a fixed
  "I couldn't find that information in the uploaded documents." rather than guessing — and in
  that case the language model is never called at all.
- Every chunk carries the ACL tags of its source document. Retrieval takes the caller's group
  membership as a **required, non-optional argument** and enforces it inside the vector search
  adapter — as a true pre-filter on Azure AI Search — so an unauthorized chunk can never reach the
  prompt or the response. There is no code path that searches without a user context.

## Key features

- **Cited, grounded answers** — inline markers, a Sources footer, and a hard no-answer fallback.
- **Security-trimmed retrieval** — group-based ACL filtering applied inside the vector store.
- **Conversational follow-ups** — the latest message is rewritten into a standalone query for
  retrieval only; history and the persisted transcript keep what the user actually typed.
- **Document management** — upload, list, inspect, reindex and delete, with live status
  (`uploaded → parsing → chunking → embedding → indexed`, or `failed` with a reason).
- **Search Explorer** — raw retrieval with scores, for verifying what the knowledge base returns
  before generation is involved.
- **Audit log** — every search and chat turn recorded with user, query, rewritten query,
  retrieved chunk IDs, answer snippet and latency.
- **Hybrid authentication** — Microsoft Entra ID (MSAL) for production, plus a seeded Developer
  Login for environments where test users and security groups cannot be created.
- **Swappable infrastructure** — nine ports, each with a local and an Azure adapter.

## Architecture overview

![Architecture](diagrams/architecture.png)

Four layers, with dependencies pointing inward only:

- **API layer** (`backend/app/api`) — routers, the auth dependency, centralized error mapping,
  request-ID middleware.
- **Domain layer** (`backend/app/domain`) — services, pure collaborators, and the interfaces
  ("ports") they depend on. It imports nothing outside the standard library except `pydantic` and
  `tiktoken`; a test enforces that boundary.
- **Providers** (`backend/app/providers`) — one local and one Azure adapter per port.
- **Composition root** (`backend/app/core/container.py`) — reads the `PROVIDER_*` switches once
  at startup and resolves every port to exactly one adapter.

The Next.js frontend holds no business logic. Its entire server-side surface is a single
`rewrites()` rule proxying `/api/*` to FastAPI, which keeps the browser same-origin (so the API
needs no CORS middleware) and keeps one authorization path.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full treatment.

## Technology stack

**Backend** — Python 3.11, FastAPI, pydantic v2 / pydantic-settings, SQLAlchemy (async) +
aiosqlite, ChromaDB, tiktoken, PyJWT, httpx/aiohttp, uv for dependency management, ruff + mypy
(strict) + pytest.

**Frontend** — Next.js 15.5 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS v4,
`@base-ui/react` primitives, TanStack React Query v5, axios, framer-motion, react-markdown +
rehype-highlight, recharts, sonner, MSAL (`@azure/msal-browser` / `@azure/msal-react`), Vitest +
Testing Library, Playwright.

**Local providers** — Ollama (`nomic-embed-text`, `qwen2.5:3b`), Chroma, SQLite, filesystem
storage, mock identity provider.

**Azure providers** — Azure OpenAI, Azure AI Search, Azure Blob Storage, Azure AI Document
Intelligence, Azure Cosmos DB (NoSQL), Microsoft Entra ID, Azure Key Vault (optional).

## Screens

The application has seven screens: Login, Dashboard, Chat, Documents, Search Explorer, Audit Log
and Settings. [USER_GUIDE.md](USER_GUIDE.md) walks through each one, including which are
admin-only.

> No screenshots are checked into this repository. `docs/Enterprise RAG Knowledge Assistant.html`
> is a self-contained bundled page kept for presentation purposes, and
> `docs/Enterprise_RAG_Pitch_Deck.pptx` is the original pitch deck.

## Repository layout

```
backend/          FastAPI service — the entire RAG implementation
  app/
    api/          Routers, DI wiring, error handlers
    core/         Settings, ProviderContainer, security, logging, middleware, Key Vault
    domain/       Models, interfaces (ports), services — no SDK imports
    providers/    local/ and azure/ adapters, one per port
  tests/          unit/ (37 files) and integration/ (10 files)
frontend/         Next.js application
  app/            App Router routes; (app) is the authenticated shell
  components/     Feature components plus ui/ primitives
  hooks/          React Query hooks, chat streaming, shortcuts
  lib/            Client-side stores, auth mode, motion tokens, utilities
  services/       One module per backend resource
  e2e/            Playwright specs
docs/             This documentation set, plus diagrams/
sample_docs/      Three fixtures used by tests and demos
infra/            Empty placeholder — no infrastructure-as-code exists yet
scripts/          Empty placeholder
dev.sh, stop.sh   Local dev orchestration (Git Bash on Windows)
```

## Installation

Prerequisites: Python 3.11+, [uv](https://docs.astral.sh/uv/), Node.js 20+, and — for the default
offline stack — [Ollama](https://ollama.com/).

```bash
git clone <repository-url>
cd RAG

# Backend
cd backend
uv sync
cp .env.example .env          # defaults are the fully local stack
cd ..

# Frontend
cd frontend
npm install
cp .env.example .env.local    # or just set BACKEND_API_URL
cd ..

# Local models (only needed for PROVIDER_EMBEDDING/PROVIDER_LLM=ollama)
ollama pull nomic-embed-text
ollama pull qwen2.5:3b
```

Set `DEV_JWT_SECRET` in `backend/.env` to any non-empty value — the container refuses to start
the mock identity provider without it.

## Running locally

```bash
./dev.sh          # starts backend on :8000 and frontend on :3000, tails both logs
./stop.sh         # frees both ports if Ctrl+C did not
```

Or run them separately:

```bash
cd backend  && uv run uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
```

Then open <http://localhost:3000>. Interactive API docs are at <http://localhost:8000/docs>.

> If port 8000 is taken, start uvicorn on another port and point the proxy at it with
> `BACKEND_API_URL` in `frontend/.env.local`. Note that `next build` bakes that value in at build
> time — a production build must be rebuilt after changing it.

## Environment variables

Names only; real values belong in `.env` files (gitignored) or Key Vault. Full annotated lists
are in `backend/.env.example` and `frontend/.env.example`, and explained in
[AZURE_SETUP.md](AZURE_SETUP.md).

**Backend switches** — `PROVIDER_STORAGE`, `PROVIDER_DOCUMENT_PARSER`, `PROVIDER_EMBEDDING`,
`PROVIDER_LLM`, `PROVIDER_VECTOR_SEARCH`, `PROVIDER_METADATA_DB`, `PROVIDER_IDENTITY`.

**Backend local** — `LOCAL_UPLOAD_DIR`, `LOCAL_CHROMA_DIR`, `SQLITE_DB_PATH`, `DEV_JWT_SECRET`,
`OLLAMA_BASE_URL`, `OLLAMA_EMBEDDING_MODEL`, `OLLAMA_CHAT_MODEL`, `OPENAI_API_KEY`,
`OPENAI_CHAT_MODEL`, `OPENAI_EMBEDDING_MODEL`.

**Backend retrieval** — `RETRIEVAL_TOP_K`, `RETRIEVAL_NO_MATCH_THRESHOLD`, `HISTORY_MAX_TURNS`,
`HISTORY_TOKEN_BUDGET`.

**Backend Azure** — `AZURE_OPENAI_*`, `AZURE_SEARCH_*`, `AZURE_DOCINTEL_*`, `AZURE_STORAGE_*`,
`AZURE_COSMOS_*`, `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_KEY_VAULT_URL`.

**Frontend** — `BACKEND_API_URL` (server-side), `NEXT_PUBLIC_AUTH_MODE`,
`NEXT_PUBLIC_ENABLE_DEV_LOGIN`, `NEXT_PUBLIC_AZURE_TENANT_ID`, `NEXT_PUBLIC_AZURE_CLIENT_ID`,
`NEXT_PUBLIC_AZURE_REDIRECT_URI`.

## Azure deployment

Azure resources for this project were provisioned manually through the portal; the application
itself has not been deployed to Azure, and `infra/` contains no infrastructure-as-code. Flipping
the `PROVIDER_*` switches to their Azure values is what moves the running application onto Azure
services. [AZURE_SETUP.md](AZURE_SETUP.md) covers provisioning; [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)
covers what a real deployment still requires.

## Authentication

Two methods coexist behind one interface. **Microsoft Entra ID** is the production path: MSAL
acquires an ID token in the browser, and `EntraIdentityProvider` validates its RS256 signature
against the tenant JWKS. **Developer Login** issues an HS256 token for one of four seeded
personas and exists because the shared training tenant this was built against does not permit
creating internal users or assigning custom security groups. Both produce the same `UserContext`,
so nothing downstream knows or cares which was used. See [AUTHENTICATION.md](AUTHENTICATION.md).

## Security

Retrieval is security-trimmed at the vector store. Group membership comes from the validated
token and is a required argument to `SearchService.search()`. Every search and chat turn is
audit-logged. [SECURITY.md](SECURITY.md) documents the model in full — **including the gaps**,
most importantly that the document and audit-log endpoints are gated on authentication but not on
group membership, and that the admin restriction is currently enforced in the UI only.

## Testing

```bash
cd backend  && uv run pytest        # 382 tests
cd frontend && npm run test         # 53 Vitest tests
cd frontend && npm run test:e2e     # 24 Playwright tests (needs the stack running)
```

See [TESTING.md](TESTING.md), which also explains the ten `test_container.py` failures that
appear when a populated `backend/.env` leaks into the test process.

## Demo users

Available with `PROVIDER_IDENTITY=mock`. Groups come from the dev-login response, not the UI list.

| Email | Groups |
| --- | --- |
| `admin@example.com` | Admin, Finance, HR, AllEmployees |
| `hr@example.com` | HR, AllEmployees |
| `finance@example.com` | Finance, AllEmployees |
| `employee@example.com` | AllEmployees |

Asking all four the same question over the same corpus is the clearest demonstration of security
trimming — see [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

## Roadmap

Sprints 1–18 are complete. Remaining work is tracked in [ROADMAP.md](ROADMAP.md); the largest
open items are server-side authorization for the admin and document endpoints,
infrastructure-as-code, and an actual Azure deployment.

## License

No license file is present in this repository. Treat the code as proprietary unless the owner
adds one.

## Contributors

Authored by the project owner (git history is a single-author line). Contribution conventions are
in [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md).
