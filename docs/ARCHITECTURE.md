# Enterprise RAG Knowledge Assistant — Architecture

> Status: greenfield / planning stage. No application code exists yet. This document is the
> canonical, human-readable architecture reference; `.claude/CLAUDE.md` carries the condensed
> version that Claude Code loads automatically each session. If the two ever drift, treat this
> file plus the original build plan (`so-i-want-to-ticklish-bunny.md`, repo root) as source of
> truth and update `.claude/CLAUDE.md` to match.

## 1. Project Summary

An enterprise RAG (Retrieval-Augmented Generation) platform built for a hackathon. It ingests
structured and unstructured organizational content (documents, policies, knowledge repos),
extracts and indexes knowledge, and lets employees ask questions in a conversational chat UI and
get cited, trustworthy answers — with access enforced per-user so people only ever see answers
sourced from documents they're allowed to view.

The hackathon brief specifically calls for an "Enterprise RAG Knowledge Assistant with Document
Intelligence": ingest scattered content, extract knowledge, support conversational semantic
search, generate cited answers, and enforce knowledge governance. Azure was chosen as the target
cloud because the brief's own language maps directly onto real, purpose-built Azure services —
Azure OpenAI + Azure AI Search + Azure AI Document Intelligence cover ingestion, semantic search,
RAG, citations, and governance largely with managed services rather than hand-rolled infra, which
matters under hackathon time pressure.

## 2. Architecture Diagram

```
                        ┌─────────────────────────┐
                        │   Frontend (Next.js)     │
                        │  Chat UI + doc upload    │
                        │  Azure Static Web Apps    │
                        │  Route Handlers:          │
                        │  - /chat  - /auth          │
                        │  (call Azure OpenAI/Search/│
                        │   Entra ID SDKs directly,  │
                        │   no backend hop)          │
                        └───┬──────────────────┬────┘
              (doc upload)  │                  │ (direct SDK calls
                            │                  │  for /chat, /auth)
                        ┌───▼──────────────────┼────────────────┐
                        │  Backend API (FastAPI)│                │
                        │  Azure Container Apps  │                │
                        │  - /ingest  - /admin    │                │
                        └──┬─────────┬─────────┬┘                │
             ┌─────────────┘         │         └──────────┐      │
             ▼                       ▼                    ▼      ▼
 ┌────────────────────┐  ┌────────────────────┐  ┌──────────────────────┐
 │ Azure AI Document   │  │ Azure OpenAI        │  │ Azure AI Search       │
 │ Intelligence        │  │ - embeddings        │  │ (vector + hybrid +    │
 │ (parse PDFs/docx/   │  │ - GPT-4o / mini     │  │ semantic ranker,      │
 │ scans → text+tables)│  │   chat completion   │  │ security-trimmed)     │
 └──────────┬──────────┘  └─────────────────────┘  └──────────┬───────────┘
            │                                                  ▲
            ▼                                                  │ index
 ┌────────────────────┐        chunk + embed        ┌─────────┴──────────┐
 │ Azure Blob Storage  │───────────────────────────▶│  Ingestion Worker    │
 │ (raw source docs)   │                             │  (chunk/embed/tag)  │
 └────────────────────┘                             └─────────────────────┘

 ┌────────────────────┐    ┌──────────────────────┐   ┌────────────────────┐
 │ Azure Cosmos DB      │    │ Azure Entra ID (AAD)  │   │ App Insights        │
 │ chat history, doc     │  │ auth + user roles/     │   │ logging, usage       │
 │ metadata, audit log  │    │ ACL groups for docs   │   │ dashboards           │
 └────────────────────┘    └──────────────────────┘   └────────────────────┘
```

**Why split Next.js/Python this way:** `/chat` and `/auth` are short-lived request/response calls
with mature JS SDKs, so routing them through Next.js API routes removes a network hop and a whole
service to deploy/monitor. `/ingest` involves Document Intelligence parsing plus chunking/embedding
over potentially large documents — a longer-running batch job that's a poor fit for serverless
route timeouts — so it stays on a dedicated Python service that can run as long as it needs to.

## 3. Component Choices & Why

| Concern | Choice | Why |
|---|---|---|
| LLM (generation) | Azure OpenAI GPT-4o-mini (fallback GPT-4o for hard queries) | Fast/cheap for most Q&A, upgrade path for complex reasoning |
| Embeddings | Azure OpenAI `text-embedding-3-small` | Cheap, good enough quality, same API surface as chat |
| Document parsing | Azure AI Document Intelligence (prebuilt-layout/read) | Handles PDFs, Word, scans, tables — matches brief's "Document Intelligence" capability directly |
| Vector store | Azure AI Search | Native hybrid search (vector + BM25 + semantic reranker) and built-in **security trimming** (filter results by user's allowed groups) — solves "knowledge governance" almost for free |
| Raw file storage | Azure Blob Storage | Standard, cheap, integrates with Document Intelligence input |
| Metadata/chat/audit | Azure Cosmos DB (NoSQL API) | Serverless, flexible schema for chat sessions + doc ACL tags + audit trail |
| Auth | Azure Entra ID (MSAL) | Enterprise SSO story fits the "enterprise" framing, and group membership feeds directly into Search security trimming |
| Backend | Python FastAPI (async) | Best ecosystem for RAG orchestration, async streaming, Azure SDKs |
| Frontend | Next.js + Tailwind, simple chat UI with streaming | Fastest to build a clean demo; simple web chat UI |
| Backend hosting | Azure Container Apps | Fast to deploy, autoscale, works well with FastAPI + Docker |
| Frontend hosting | Azure Static Web Apps | Free tier, trivial CI/CD from a repo |
| Secrets | Azure Key Vault | Keep API keys out of code/config |
| Monitoring | Application Insights | Query volume, latency, error tracking for demo credibility |

## 4. Core Pipelines

### 4.1 Ingestion pipeline

1. User/admin uploads a document via the frontend → stored in Blob Storage.
2. Backend triggers Document Intelligence to extract text, tables, and layout structure
   (preserves headers/sections — important for citation accuracy).
3. Chunk the extracted content (~500–800 tokens, ~100 token overlap), splitting on
   section/heading boundaries where possible rather than arbitrary token cutoffs.
4. Generate embeddings per chunk via Azure OpenAI.
5. Push chunks + embeddings + metadata (source filename, page/section, doc ACL tags, upload
   timestamp) into an Azure AI Search index.

Ingestion is deliberately a Python FastAPI batch job (`/ingest`), not a Next.js route, because
Document Intelligence parsing + chunking + embedding is longer-running than serverless route
timeouts comfortably allow.

### 4.2 Retrieval + answer generation ("RAG implementation")

Implemented entirely in the Next.js `/chat` Route Handler, calling Azure OpenAI/Search SDKs
directly — no FastAPI hop.

1. User sends a message; `/chat` loads recent chat history from Cosmos DB for context.
2. LLM rewrites the query into a standalone question using chat history, so follow-ups like
   "what about last year?" resolve correctly.
3. Hybrid search against Azure AI Search: vector similarity + keyword + semantic reranking,
   filtered by the user's Entra ID group claims (security trimming — users only ever retrieve
   chunks from documents they're allowed to see). Filter construction (group claims → OData
   filter) lives in one shared, exported function rather than being inlined in the route handler,
   so any future consumer of search results (admin preview tool, bot front-end) reuses it instead
   of reimplementing it.
4. If the top result's semantic reranker score is below a fixed threshold, skip generation and
   return the fixed fallback message ("not found in knowledge base"). Otherwise, top-k chunks are
   assembled into a prompt with explicit instructions to answer only from provided context and to
   cite sources inline (e.g., `[1]`, `[2]`), numbered in the order chunks are injected into the
   prompt.
5. GPT-4o-mini streams the answer back to the frontend via SSE; before rendering, validate that
   every `[n]` citation in the output has a corresponding footer entry (drop or flag any that
   don't, to prevent fabricated citation numbers). Citations map to a footer list with document
   name + section/page (and a link back to the source in Blob Storage where possible).
6. Log the query, retrieved chunk IDs, and answer to Cosmos DB (audit trail — also useful later
   for a "gaps in knowledge base" analytics view).

### 4.3 Knowledge governance

- Document ACL tags (e.g., department, sensitivity level) are set explicitly by an admin/uploader
  through the admin UI at upload time — not inferred from folder path or file metadata. This is a
  security control: silent mistagging from folder-derived tags would mean silently wrong access
  control, whereas a required manual tag step fails visibly (upload blocked until tagged) rather
  than invisibly.
- Azure AI Search filter expression is built from the authenticated user's Entra ID group
  membership on every query — this is what makes access "secure enterprise-wide" rather than a
  shared index everyone can query. There is no "query without a user context" code path.
- Admin view: list ingested docs, re-index/delete, see who queried what (audit log).

## 5. Repo Layout

All folders below are currently **empty placeholders** — nothing has been implemented yet.

- `backend/` — FastAPI app scoped to `/ingest` + `/admin` only (`app/routers`, `app/services`,
  `app/core` subfolders already scaffolded).
- `frontend/` — Next.js chat UI. Also contains the `/chat` and `/auth` API routes, which call
  Azure directly.
- `infra/` — infra-as-code (Bicep/Terraform) for provisioning Azure resources.
- `scripts/` — one-off scripts (e.g. standalone ingestion test runner).
- `sample_docs/` — sample PDFs/docx used to validate the ingestion pipeline end-to-end.
- `docs/` — this document, plus supporting materials (e.g. pitch deck).

`.agents/skills/` and `skills-lock.json` are Claude Code tooling artifacts, not part of the RAG
application architecture.

## 6. Environment Variables (expected once implementation starts)

Names only — no values belong in source control. Split by which service consumes them:

**Next.js** (`/chat`, `/auth`):
- `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_CHAT_DEPLOYMENT`,
  `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`
- `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_API_KEY`, `AZURE_SEARCH_INDEX_NAME` (query-time,
  read-only)
- `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` (Entra ID app registration for MSAL)
- `COSMOS_DB_CONNECTION_STRING`, `COSMOS_DB_DATABASE_NAME` (chat history)

**Python backend** (`/ingest`, `/admin`):
- `AZURE_DOCINTEL_ENDPOINT`, `AZURE_DOCINTEL_API_KEY`
- `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_CONTAINER_NAME`
- `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_API_KEY` (write access, for indexing)
- `COSMOS_DB_CONNECTION_STRING`, `COSMOS_DB_DATABASE_NAME` (doc metadata/audit log)

**Both:** `APPLICATIONINSIGHTS_CONNECTION_STRING`.

Actual values go in Azure Key Vault (prod) and a local `.env` (gitignored) for dev.

## 7. Build Order

**Day 1 — Infra + ingestion**
- Provision Azure resources: OpenAI, AI Search, Blob Storage, Document Intelligence, Cosmos DB,
  Key Vault.
- Build ingestion worker: upload → parse → chunk → embed → index. `/ingest` request contract
  requires ACL tags to be supplied (admin/uploader-selected, not folder-derived) — refuse to
  index a document without them, even in the script-only Day 1 flow.
- Define retry/backoff behavior for Document Intelligence timeouts, malformed files, and
  embedding rate limits, plus a decision on duplicate re-uploads of the same document (replace
  old chunks vs. version vs. block) — decide while building the worker, not during Day 4
  edge-case testing.
- Validate end-to-end with 3–5 sample docs via a script (no UI yet).
- After ingesting sample docs, run known-answerable and known-unanswerable test queries against
  Azure AI Search to empirically pick the semantic-reranker score threshold used for no-match
  detection in `/chat` (Day 2). Hardcode as a named constant; record the chosen value and how it
  was derived in `.claude/CLAUDE.md`.

**Day 2 — RAG backend + basic chat UI**
- Next.js `/chat` Route Handler: retrieval + prompt construction + streaming generation (SSE) +
  citations, calling Azure OpenAI/Search directly. Applies the Day 1 score threshold for no-match
  fallback, and validates generated `[n]` citations against the actual retrieved-chunk footer
  before rendering.
- FastAPI `/ingest` endpoint wired to the Day 1 pipeline, enforcing the required-ACL-tag
  contract.
- Next.js chat UI: send message, stream response, render citations. Doc upload UI includes the
  mandatory tag-selection step (blocks submission until tags are set).

**Day 3 — Auth, governance, conversational memory**
- Entra ID login (MSAL) on frontend; Next.js `/auth` Route Handler validates tokens directly (no
  backend hop).
- Security trimming filter wired into Search queries using group claims, via the shared
  filter-construction function introduced in the pipeline design.
- Chat history persistence in Cosmos DB + query rewriting for follow-ups. Decide the
  chat-history token budget fed into query-rewrite/generation prompts (e.g., last N turns or a
  token-budget trim) before shipping this.
- Admin page: doc list, delete/re-index, basic audit log view.

**Day 4 — Polish + deploy + demo prep**
- Deploy backend to Container Apps, frontend to Static Web Apps.
- Application Insights dashboard (query volume, latency).
- Edge-case testing: unanswerable questions (should say "not found in knowledge base," not
  hallucinate — verified via the Day 1 score threshold), large PDFs, scanned docs, plus the
  ingestion failure/retry and duplicate-upload behavior decided on Day 1.
- Prepare demo script covering: upload → ask question → cited answer → follow-up question →
  access-denied example (governance) → admin dashboard.

**Stretch goals (if time remains)**
- Thumbs up/down feedback on answers, logged for a "knowledge gap" report.
- Analytics dashboard: most-asked questions, docs with no good matches.
- Teams/Slack bot front-end via Azure Bot Service, reusing the same `/chat` API.
- Text-to-SQL or structured-data connector for spreadsheets/DB tables alongside document RAG.

## 8. Conventions (decided ahead of implementation)

- **Citations**: inline `[1]`, `[2]` markers in generated answers, mapped to a footer list of
  `{document name, section/page}`. Never answer without at least one citation unless the model
  explicitly states the knowledge base has no relevant content.
- **Grounding rule**: system prompt must instruct the model to answer *only* from retrieved
  context; if nothing relevant is retrieved, say so rather than falling back to general
  knowledge.
- **Chunking**: ~500–800 tokens per chunk, ~100 token overlap, prefer splitting on
  section/heading boundaries over arbitrary token cutoffs.
- **Security trimming is mandatory, not optional**: every retrieval query must include the
  caller's group-membership filter — there is no "query without a user context" code path.
- **Backend**: async FastAPI throughout the Python ingestion/admin service (Azure SDK calls,
  OpenAI calls) — avoid blocking calls in request handlers.
- **Next.js API routes call Azure directly**: `/chat` and `/auth` use Azure SDKs (OpenAI, Search,
  MSAL) straight from Next.js Route Handlers — no proxying through Python. Use Route Handlers
  (not Server Actions) for `/chat` so streaming responses work.
- **No secrets in code or docs**: only variable names are documented here; real values live in
  Key Vault / local `.env`.

## 9. Verification Plan

**Ingestion**: confirm a sample PDF/docx/scanned doc all produce indexed chunks with correct
metadata (check via a script that queries Azure AI Search directly).

**RAG quality**: run a fixed set of test questions with known answers against the sample corpus;
check citations point to the correct source document/section.

**Governance**: log in as two test users with different group memberships; confirm each only
retrieves/answers from documents their group is allowed to see.

**End-to-end demo**: full flow (upload → ask → cited answer → follow-up → admin view) run live
before presenting.
