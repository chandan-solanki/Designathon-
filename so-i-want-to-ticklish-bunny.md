# Enterprise RAG Knowledge Assistant — Hackathon Build Plan

## Context

The hackathon brief asks for an "Enterprise RAG Knowledge Assistant with Document Intelligence": ingest scattered structured/unstructured content, extract knowledge, support conversational semantic search, generate cited answers, and enforce knowledge governance. The project directory (`e:\All Projects\RAG`) is currently empty — this is a greenfield build.

Constraints gathered from the user: multi-day/week team timeline, OpenAI as the model provider, simple web chat UI for the demo, and Azure as the target cloud. Azure is a strong fit beyond just "the cloud they have credits for" — the brief's own phrase "Document Intelligence" maps directly to **Azure AI Document Intelligence**, a real Azure service purpose-built for extracting text/tables/structure from PDFs, scans, and Office docs. Building around Azure OpenAI + Azure AI Search + Document Intelligence lets the team hit every "expected capability" in the brief with managed services instead of hand-rolled infra, which matters a lot under hackathon time pressure.

Goal of this plan: give the team a concrete architecture and a day-by-day build order they can start executing immediately.

**Scope of this session:** the user has asked to stop short of writing application code for now. The only deliverables to produce on approval are (1) this plan document and (2) a `CLAUDE.md` file at `.claude/CLAUDE.md` (Claude Code's standard project-instructions location, auto-loaded each session — not the repo root) that captures the architecture/conventions so any future Claude Code session (or teammate) has full context before code exists. Empty scaffold folders (`backend/`, `frontend/`, `infra/`, `sample_docs/`, `scripts/`) were created in a prior turn and are left in place as placeholders, but no source files, dependency manifests, or Azure resources will be created in this pass. Actual implementation (Day 1–4 build order below) starts in a later, separately approved session.

## Architecture Overview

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

## Component Choices & Why

| Concern | Choice | Why |
|---|---|---|
| LLM (generation) | Azure OpenAI GPT-4o-mini (fallback GPT-4o for hard queries) | Fast/cheap for most Q&A, upgrade path for complex reasoning |
| Embeddings | Azure OpenAI `text-embedding-3-small` | Cheap, good enough quality, same API surface as chat |
| Document parsing | Azure AI Document Intelligence (prebuilt-layout/read) | Handles PDFs, Word, scans, tables — matches brief's "Document Intelligence" capability directly |
| Vector store | Azure AI Search | Native hybrid search (vector + BM25 + semantic reranker) and built-in **security trimming** (filter results by user's allowed groups) — solves "knowledge governance" almost for free |
| Raw file storage | Azure Blob Storage | Standard, cheap, integrates with Document Intelligence input |
| Metadata/chat/audit | Azure Cosmos DB (NoSQL API) | Serverless, flexible schema for chat sessions + doc ACL tags + audit trail |
| Auth | Azure Entra ID (MSAL) | Enterprise SSO story fits the "enterprise" framing, and group membership feeds directly into Search security trimming |
| Backend | Python FastAPI | Best ecosystem for RAG orchestration, async streaming, Azure SDKs |
| Frontend | Next.js + Tailwind, simple chat UI with streaming | Fastest to build a clean demo; per user's choice of "simple web chat UI" |
| Backend hosting | Azure Container Apps | Fast to deploy, autoscale, works well with FastAPI + Docker |
| Frontend hosting | Azure Static Web Apps | Free tier, trivial CI/CD from a repo |
| Secrets | Azure Key Vault | Keep API keys out of code/config |
| Monitoring | Application Insights | Query volume, latency, error tracking for demo credibility |

## Core Pipelines

### 1. Ingestion pipeline
1. User/admin uploads a document via the frontend → stored in Blob Storage.
2. Backend triggers Document Intelligence to extract text, tables, and layout structure (preserves headers/sections — important for citation accuracy).
3. Chunk the extracted content (~500–800 tokens, overlap ~100 tokens, split on section boundaries where possible, not mid-sentence).
4. Generate embeddings per chunk via Azure OpenAI.
5. Push chunks + embeddings + metadata (source filename, page/section, doc ACL tags, upload timestamp) into an Azure AI Search index.

### 2. Retrieval + answer generation ("RAG implementation")
Implemented entirely in the Next.js `/chat` Route Handler, calling Azure OpenAI/Search SDKs directly — no FastAPI hop.
1. User sends a message; `/chat` loads recent chat history from Cosmos DB for context.
2. LLM rewrites the query into a standalone question using chat history, so follow-ups like "what about last year?" resolve correctly. (Firmly in scope, not optional — see Day 3.)
3. Hybrid search against Azure AI Search: vector similarity + keyword + semantic reranking, filtered by the user's Entra ID group claims (security trimming — users only ever retrieve chunks from documents they're allowed to see). Filter-construction (group claims → OData filter) lives in one shared, exported function rather than being inlined in the route handler, so any future consumer of search results (admin preview tool, bot front-end) reuses it instead of reimplementing it.
4. If the top result's semantic reranker score is below a fixed threshold, skip generation and return the fixed fallback message ("not found in knowledge base") — see Day 1 for how the threshold is set. Otherwise, top-k chunks are assembled into a prompt with explicit instructions to answer only from provided context and to cite sources inline (e.g., `[1]`, `[2]`), numbered in the order chunks are injected into the prompt.
5. GPT-4o-mini streams the answer back to the frontend via SSE; before rendering, validate that every `[n]` citation in the output has a corresponding footer entry (drop or flag any that don't, to prevent fabricated citation numbers). Citations map to a footer list with document name + section/page (and a link back to the source in Blob Storage where possible).
6. Log the query, retrieved chunk IDs, and answer to Cosmos DB (audit trail — also useful later for a "gaps in knowledge base" analytics view).

### 3. Knowledge governance
- Document ACL tags (e.g., department, sensitivity level) set explicitly by an admin/uploader through the admin UI at upload time — not inferred from folder path or file metadata. This is a security control: silent mistagging from folder-derived tags would mean silently wrong access control, whereas a required manual tag step fails visibly (upload blocked until tagged) rather than invisibly.
- Azure AI Search filter expression built from the authenticated user's Entra ID group membership on every query — this is what makes access "secure enterprise-wide" rather than a shared index everyone can query.
- Admin view: list ingested docs, re-index/delete, see who queried what (audit log).

## Build Order (multi-day team)

**Day 1 — Infra + ingestion**
- Provision Azure resources: OpenAI, AI Search, Blob Storage, Document Intelligence, Cosmos DB, Key Vault.
- Build ingestion worker: upload → parse → chunk → embed → index. `/ingest` request contract requires ACL tags to be supplied (admin/uploader-selected, not folder-derived) — refuse to index a document without them, even in the script-only Day 1 flow.
- Define retry/backoff behavior for Document Intelligence timeouts, malformed files, and embedding rate limits, plus a decision on duplicate re-uploads of the same document (replace old chunks vs. version vs. block) — decide while building the worker, not during Day 4 edge-case testing.
- Validate end-to-end with 3–5 sample docs via a script (no UI yet).
- After ingesting sample docs, run known-answerable and known-unanswerable test queries against Azure AI Search to empirically pick the semantic-reranker score threshold used for no-match detection in `/chat` (Day 2). Hardcode as a named constant; record the chosen value and how it was derived in CLAUDE.md.

**Day 2 — RAG backend + basic chat UI**
- Next.js `/chat` Route Handler: retrieval + prompt construction + streaming generation (SSE) + citations, calling Azure OpenAI/Search directly. Applies the Day 1 score threshold for no-match fallback, and validates generated `[n]` citations against the actual retrieved-chunk footer before rendering.
- FastAPI `/ingest` endpoint wired to the Day 1 pipeline, enforcing the required-ACL-tag contract.
- Next.js chat UI: send message, stream response, render citations. Doc upload UI includes the mandatory tag-selection step (blocks submission until tags are set).

**Day 3 — Auth, governance, conversational memory**
- Entra ID login (MSAL) on frontend; Next.js `/auth` Route Handler validates tokens directly (no backend hop).
- Security trimming filter wired into Search queries using group claims, via the shared filter-construction function introduced in the pipeline design.
- Chat history persistence in Cosmos DB + query rewriting for follow-ups (in scope, not optional). Decide the chat-history token budget fed into query-rewrite/generation prompts (e.g., last N turns or a token-budget trim) before shipping this.
- Admin page: doc list, delete/re-index, basic audit log view.

**Day 4 — Polish + deploy + demo prep**
- Deploy backend to Container Apps, frontend to Static Web Apps.
- Application Insights dashboard (query volume, latency).
- Edge-case testing: unanswerable questions (should say "not found in knowledge base," not hallucinate — verified via the Day 1 score threshold), large PDFs, scanned docs, plus the ingestion failure/retry and duplicate-upload behavior decided on Day 1.
- Prepare demo script covering: upload → ask question → cited answer → follow-up question → access-denied example (governance) → admin dashboard.

**Stretch goals (if time remains)**
- Thumbs up/down feedback on answers, logged for a "knowledge gap" report.
- Analytics dashboard: most-asked questions, docs with no good matches.
- Teams/Slack bot front-end via Azure Bot Service, reusing the same `/chat` API.
- Text-to-SQL or structured-data connector for spreadsheets/DB tables alongside document RAG.

## CLAUDE.md Content Plan

The `.claude/CLAUDE.md` created on approval will contain:
- **Project summary**: one paragraph — what the assistant is, who it's for, the enterprise RAG framing.
- **Architecture summary**: condensed version of the diagram/table above (services used and why), so a fresh session doesn't need to re-derive the stack.
- **Repo layout**: what lives in `backend/`, `frontend/`, `infra/`, `scripts/`, `sample_docs/` (folders exist now but are empty — noted as such).
- **Environment variables / secrets expected**: names only (e.g. `AZURE_OPENAI_ENDPOINT`, `AZURE_SEARCH_ENDPOINT`, `AZURE_DOCINTEL_ENDPOINT`, `COSMOS_DB_CONNECTION_STRING`, `AZURE_STORAGE_CONNECTION_STRING`), no values — this is documentation, not a `.env` file.
- **Build order pointer**: reference to the Day 1–4 sequence in this plan so future sessions know what to build next and in what order.
- **Conventions to follow once code exists**: e.g. FastAPI async patterns, citation format (`[1]`, `[2]` mapped to a source list), "answer only from retrieved context" system-prompt rule — captured now so they're decided once rather than re-litigated per session.

This file is documentation only — it does not itself require any Azure credentials or running services to be accurate.

## Verification

**For this session (plan + CLAUDE.md only):** read `CLAUDE.md` back after creation to confirm it accurately reflects this plan and contains no invented file paths or claims about code that doesn't exist yet.

**For the later implementation phase:**
- Ingestion: confirm a sample PDF/docx/scanned doc all produce indexed chunks with correct metadata (check via a script that queries Azure AI Search directly).
- RAG quality: run a fixed set of test questions with known answers against the sample corpus; check citations point to the correct source document/section.
- Governance: log in as two test users with different group memberships; confirm each only retrieves/answers from documents their group is allowed to see.
- End-to-end demo: full flow (upload → ask → cited answer → follow-up → admin view) run live before presenting.
