# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# Enterprise RAG Knowledge Assistant

## Project Summary

An enterprise RAG (Retrieval-Augmented Generation) platform built for a hackathon. It ingests structured and unstructured organizational content (documents, policies, knowledge repos), extracts and indexes knowledge, and lets employees ask questions in a conversational chat UI and get cited, trustworthy answers — with access enforced per-user so people only ever see answers sourced from documents they're allowed to view.

Status: **greenfield, planning stage** — no application code exists yet. The repo currently contains only this file and empty placeholder folders (see Repo Layout). See the full architecture/build plan referenced below before writing any code.

## Development Commands

None yet — there is no `package.json`, `requirements.txt`/`pyproject.toml`, or any source file in the repo, so there are no build, lint, or test commands to run. Once the backend and frontend scaffolding described below is created, this section must be updated with the real commands (e.g. `uvicorn` run command and `pytest` invocation for the backend, `npm run dev`/`build`/`lint` for the frontend) — do not invent commands before that scaffolding exists.

## Architecture

- **Frontend**: Next.js + Tailwind, simple streaming chat UI. Hosted on Azure Static Web Apps. Also owns `/chat` and `/auth` as Next.js API routes, calling Azure OpenAI, Azure AI Search, and Entra ID/MSAL directly via their JS SDKs — no Python hop for these.
- **Backend**: Python FastAPI, exposing only `/ingest` and `/admin`. Hosted on Azure Container Apps. Scoped this way because Document Intelligence parsing + chunking + embedding is a longer-running batch job that doesn't fit serverless API route timeouts, and Python's chunking/embedding tooling is more mature than the JS equivalents.
- **LLM**: Azure OpenAI GPT-4o-mini for generation (fallback to GPT-4o for harder queries).
- **Embeddings**: Azure OpenAI `text-embedding-3-small`.
- **Document parsing**: Azure AI Document Intelligence (prebuilt-layout/read) — extracts text, tables, and structure from PDFs, Word docs, and scans.
- **Vector store / retrieval**: Azure AI Search — hybrid search (vector + BM25 + semantic reranker) with **security-trimmed** queries (results filtered by the caller's Entra ID group membership).
- **Raw file storage**: Azure Blob Storage.
- **Metadata / chat history / audit log**: Azure Cosmos DB (NoSQL API).
- **Auth**: Azure Entra ID (MSAL) — group membership feeds directly into Search security trimming.
- **Secrets**: Azure Key Vault.
- **Monitoring**: Application Insights.

Why Azure specifically: the brief's own language ("Document Intelligence") maps to a real Azure service built for exactly this. Azure OpenAI + Azure AI Search + Document Intelligence covers ingestion, semantic search, RAG, citations, and governance largely with managed services rather than hand-rolled infra — important under hackathon time pressure.

Why split Next.js/Python this way: `/chat` and `/auth` are short-lived request/response calls with mature JS SDKs, so routing them through Next.js API routes removes a network hop and a whole service to deploy/monitor. `/ingest` involves Document Intelligence parsing plus chunking/embedding over potentially large documents — a longer-running batch job that's a poor fit for serverless route timeouts — so it stays on a dedicated Python service that can run as long as it needs to.

Full architecture diagram, component rationale, pipeline details, and day-by-day build order live in the plan doc: `C:\Users\LeGenD\.claude\plans\so-i-want-to-ticklish-bunny.md` (copy or fold its contents into this repo's `/docs` once implementation starts).

## Repo Layout

All of the following exist as **empty placeholder folders** — nothing has been implemented yet:

- `backend/` — FastAPI app scoped to `/ingest` + `/admin` only (`app/routers`, `app/services`, `app/core` subfolders already scaffolded).
- `frontend/` — Next.js chat UI. Also contains the `/chat` and `/auth` API routes, which call Azure directly.
- `infra/` — infra-as-code (Bicep/Terraform) for provisioning Azure resources.
- `scripts/` — one-off scripts (e.g. standalone ingestion test runner).
- `sample_docs/` — sample PDFs/docx used to validate the ingestion pipeline end-to-end.

`.agents/skills/` and `skills-lock.json` are Claude Code tooling artifacts, not part of the RAG application architecture.

## Environment Variables (expected once implementation starts)

Names only — no values belong in this file or in source control. Split by which service consumes them:

- **Next.js** (`/chat`, `/auth`): `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_CHAT_DEPLOYMENT`, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`; `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_API_KEY`, `AZURE_SEARCH_INDEX_NAME` (query-time, read-only); `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` (Entra ID app registration for MSAL); `COSMOS_DB_CONNECTION_STRING`, `COSMOS_DB_DATABASE_NAME` (chat history).
- **Python backend** (`/ingest`, `/admin`): `AZURE_DOCINTEL_ENDPOINT`, `AZURE_DOCINTEL_API_KEY`; `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_CONTAINER_NAME`; `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_API_KEY` (write access, for indexing); `COSMOS_DB_CONNECTION_STRING`, `COSMOS_DB_DATABASE_NAME` (doc metadata/audit log).
- **Both**: `APPLICATIONINSIGHTS_CONNECTION_STRING`.

Actual values go in Azure Key Vault (prod) and a local `.env` (gitignored) for dev.

## Build Order

1. **Day 1**: Provision Azure resources; build and validate the ingestion pipeline (upload → Document Intelligence parse → chunk → embed → index) via a standalone script, no UI.
2. **Day 2**: Next.js `/chat` and `/auth` API routes (calling Azure OpenAI/Search/Entra directly); Python `/ingest` endpoint; basic chat UI with streaming responses and citations.
3. **Day 3**: Entra ID auth, security-trimmed retrieval, chat history + query rewriting for follow-ups, admin doc-management page.
4. **Day 4**: Deploy, monitoring dashboard, edge-case testing, demo script.

Full detail per day is in the plan doc referenced above.

## Conventions (decided ahead of implementation, so they're not re-litigated per session)

- **Citations**: inline `[1]`, `[2]` markers in generated answers, mapped to a footer list of `{document name, section/page}`. Never answer without at least one citation unless the model explicitly states the knowledge base has no relevant content.
- **Grounding rule**: system prompt must instruct the model to answer *only* from retrieved context; if nothing relevant is retrieved, say so rather than falling back to general knowledge.
- **Chunking**: ~500–800 tokens per chunk, ~100 token overlap, prefer splitting on section/heading boundaries over arbitrary token cutoffs.
- **Security trimming is mandatory, not optional**: every retrieval query must include the caller's group-membership filter — there is no "query without a user context" code path.
- **Backend**: async FastAPI throughout the Python ingestion/admin service (Azure SDK calls, OpenAI calls) — avoid blocking calls in request handlers.
- **Next.js API routes call Azure directly**: `/chat` and `/auth` use Azure SDKs (OpenAI, Search, MSAL) straight from Next.js Route Handlers — no proxying through Python. Use Route Handlers (not Server Actions) for `/chat` so streaming responses work.
- **No secrets in code or CLAUDE.md**: only variable names are documented here; real values live in Key Vault / local `.env`.
