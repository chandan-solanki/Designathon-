# Deployment Guide

Getting the system running — locally in full detail, and honestly about what production still
requires.

> **Current state:** the application has never been deployed. There is no Dockerfile, no
> infrastructure-as-code (`infra/` holds only a `.gitkeep`), and no CI pipeline (`.github/` does not
> exist). Azure *resources* were provisioned manually and the app can run against them from a
> developer machine. §7 describes what a real deployment would need; it is a plan, not a record.

---

## 1. Prerequisites

| Requirement | Notes |
| --- | --- |
| Python 3.11+ | `backend/.python-version` pins 3.11 |
| [uv](https://docs.astral.sh/uv/) | Dependency management; `uv.lock` is committed |
| Node.js 20+ | Next.js 15 |
| Ollama | Only for the default offline stack |
| Git Bash | `dev.sh` / `stop.sh` are bash scripts using `netstat`/`taskkill` |

## 2. Clone and install

```bash
git clone <repository-url>
cd RAG
```

**Backend**

```bash
cd backend
uv sync                # creates .venv from uv.lock
cp .env.example .env
```

Edit `.env` — for the fully local stack the only change required is:

```bash
DEV_JWT_SECRET=<any-non-empty-string>
```

The container refuses to build `MockIdentityProvider` without it, so this is not optional.

**Frontend**

```bash
cd ../frontend
npm install
cp .env.example .env.local     # optional; defaults are correct for a backend on :8000
```

**Local models** (only for `PROVIDER_EMBEDDING=ollama` / `PROVIDER_LLM=ollama`):

```bash
ollama pull nomic-embed-text
ollama pull qwen2.5:3b
ollama serve                   # if not already running as a service
```

## 3. Database initialization

**Nothing to do.** Both backends bootstrap themselves:

- **SQLite** — `create_all_sync()` runs during `build_container()` and creates the four tables plus
  the parent directory. The file lands at `SQLITE_DB_PATH` (default `./data/app.db`).
- **Chroma** — creates its collection under `LOCAL_CHROMA_DIR` on first use.
- **Cosmos** — `LazyCosmosContainer` creates the database and all four containers on first use.
- **Azure AI Search** — the index is created or updated on first use.

To reset local state completely, delete `backend/data/` and restart.

> There are **no migrations**. `create_all` creates missing tables and never alters existing ones,
> so a schema change means deleting the database and re-ingesting. Alembic is the obvious addition
> before any deployment holding real data.

## 4. Running locally

**Both services at once** (from the repo root, in Git Bash):

```bash
./dev.sh
```

Frees ports 8000 and 3000, starts uvicorn (`--reload`) and `next dev`, logs to `.dev-logs/`, tails
both, and tree-kills both on Ctrl+C. `./stop.sh` frees the ports if that fails.

**Separately**, which is easier to debug:

```bash
cd backend  && uv run uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
```

| URL | What |
| --- | --- |
| <http://localhost:3000> | Application |
| <http://localhost:8000/docs> | Swagger UI |
| <http://localhost:8000/api/v1/health> | Provider wiring status |

**Verify:** `/health` returns `providers_configured: true`; sign in as Admin User; upload
`sample_docs/it_security_policy.pdf` with tag `AllEmployees`; wait for `indexed`; ask "What is the
password policy?" and confirm a cited answer.

### If port 8000 is taken

```bash
cd backend && uv run uvicorn app.main:app --reload --port 8001
echo "BACKEND_API_URL=http://localhost:8001" > frontend/.env.local
```

> `dev.sh` hardcodes 8000, so it will not work with this override — start the services separately.
> And because `BACKEND_API_URL` is read inside `rewrites()`, **a production build bakes it in**: a
> `next build` must be re-run after changing it, not just restarted.

## 5. Configuration reference

Full annotated lists live in `backend/.env.example` and `frontend/.env.example`.

**Provider switches** — the whole deployment topology:

```bash
PROVIDER_STORAGE=local            # local | azure
PROVIDER_DOCUMENT_PARSER=local    # local | azure
PROVIDER_EMBEDDING=ollama         # openai | ollama | azure
PROVIDER_LLM=ollama               # openai | ollama | azure   (openai is NOT implemented)
PROVIDER_VECTOR_SEARCH=local      # local | azure
PROVIDER_METADATA_DB=sqlite       # sqlite | cosmos
PROVIDER_IDENTITY=mock            # mock | entra
```

**Retrieval tuning:**

```bash
RETRIEVAL_TOP_K=5
RETRIEVAL_NO_MATCH_THRESHOLD=0.35   # provider-specific; retune for Azure AI Search
HISTORY_MAX_TURNS=10
HISTORY_TOKEN_BUDGET=2000
```

Azure settings are covered in [AZURE_SETUP.md](AZURE_SETUP.md).

## 6. Running against Azure

Flip switches incrementally, checking `/health` after each. See
[AZURE_SETUP.md](AZURE_SETUP.md) §11.

Two things that bite:

- **Reindex after changing the embedding provider or vector store.** Vectors do not migrate, and
  embeddings from different models are not comparable.
- **Retune `RETRIEVAL_NO_MATCH_THRESHOLD`** against real Azure scores using the Search Explorer.

## 7. Deploying for real — what is still required

Everything in this section is **unimplemented**. It is the gap analysis, not a procedure.

### 7.1 Containerize the backend

No Dockerfile exists. A minimal one:

```dockerfile
FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY app ./app
EXPOSE 8000
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Then Azure Container Apps or App Service. Container Apps fits better: ingestion is synchronous and
can be slow, so a generous request timeout and scale-to-zero both help.

**Do not bake `.env` into the image.** Use Key Vault (`AZURE_KEY_VAULT_URL`) with a managed
identity, which the code already supports.

### 7.2 Host the frontend

Azure Static Web Apps is the natural fit, with one catch: the app relies on the Next.js
`rewrites()` proxy, so the deployment must preserve server-side rewriting (Static Web Apps' Next.js
support, or Container Apps / App Service running `next start`).

`BACKEND_API_URL` must point at the backend's public URL **at build time**.

### 7.3 Networking and TLS

- TLS terminated in front of both processes.
- The backend should not be publicly reachable — only the frontend needs to reach it. If it is
  public, note that it has **no CORS middleware**, which limits browser access from other origins
  but is not an authorization control.
- Confirm the platform does not buffer `text/event-stream`; the app already sets
  `X-Accel-Buffering: no`.

### 7.4 Before any real data

From [SECURITY.md](SECURITY.md) §8, the blocking items:

- [ ] `PROVIDER_IDENTITY=entra`; `NEXT_PUBLIC_ENABLE_DEV_LOGIN=false`
- [ ] **Add `require_admin` to the admin router** — the audit log is currently readable by any
      authenticated user
- [ ] **Enforce document ACLs** on list/get/delete/reindex — currently any authenticated user can
      delete any document
- [ ] Secrets in Key Vault; rotate anything that has been in a local `.env`
- [ ] Rate limiting on `/auth/dev-login`, `/chat`, `/search`, `/documents/upload`
- [ ] Security headers including CSP
- [ ] Audit failed authentication attempts

### 7.5 Operational readiness

- **Health probes** — point liveness at `GET /api/v1/health`. Note it returns 200 even when
  providers are unconfigured (deliberately, so the reason is reportable); a readiness probe should
  check `providers_configured` in the body, not just the status code.
- **Logs** — the backend emits structured JSON to stdout. Ship it somewhere retained.
- **Telemetry** — Application Insights is accepted as config but nothing is instrumented. Wiring
  OpenTelemetry is genuine work.
- **Backups** — Cosmos and Blob have platform options; enable them. The audit log has no retention
  policy and grows without bound; a Cosmos TTL is the natural fix.
- **Ingestion timeouts** — the pipeline is synchronous. A large PDF plus OCR can approach a gateway
  timeout. Either raise the platform timeout or move `_run_pipeline` behind a queue.

### 7.6 CI/CD

None exists. A first pipeline should run, on every PR:

```bash
cd backend  && uv run ruff check . && uv run mypy app && uv run pytest
cd frontend && npm run lint && npx tsc --noEmit && npm run test
```

Note that `pytest` needs a clean `.env` in CI (copy `.env.example`), or the ten `test_container.py`
failures described in [TESTING.md](TESTING.md) §5 will appear.

## 8. Post-deployment verification

1. `/health` → `providers_configured: true`.
2. Sign in with a real Entra account.
3. Upload a document; confirm `indexed`.
4. Ask a question; confirm the answer is cited.
5. **Sign in as a user in a different group and ask the same question** — confirm they cannot see
   the restricted content. This is the check that matters most.
6. Confirm the audit log recorded both turns.

## 9. Rollback

State to consider:

- **Vector index** — schema changes are applied on first use. Reverting a schema change means
  recreating the index and reindexing.
- **Cosmos / SQLite** — no migrations, so no down-migrations. Schema changes are additive in
  practice.
- **Blob storage** — untouched by application version changes.

The safest rollback is redeploying the previous image with the same configuration. Reverting a
change to chunking or embedding additionally requires reindexing every document.
