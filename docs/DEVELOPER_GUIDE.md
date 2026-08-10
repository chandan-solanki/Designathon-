# Developer Guide

Orientation for someone about to make their first change.

---

## 1. First hour

```bash
git clone <repository-url> && cd RAG

cd backend
uv sync
cp .env.example .env
#   set DEV_JWT_SECRET to any non-empty value
cd ../frontend
npm install
cd ..

ollama pull nomic-embed-text && ollama pull qwen2.5:3b   # for the default offline stack

./dev.sh
```

Open <http://localhost:3000>, sign in as **Admin User**, upload
`sample_docs/it_security_policy.pdf` with the `AllEmployees` tag, wait for `indexed`, then ask
"What is the password policy?" in Chat. If you get a cited answer, everything works.

Then confirm the suites run:

```bash
cd backend  && uv run pytest      # see TESTING.md §5 about test_container.py
cd frontend && npm run test
```

## 2. Project map

```
backend/app/api/        HTTP: routers, DI wiring, error handlers
backend/app/domain/     Business rules — models, interfaces, services. No SDKs.
backend/app/providers/  Adapters: local/ and azure/
backend/app/core/       Settings, ProviderContainer, security, logging, middleware
backend/tests/          unit/ and integration/
frontend/app/           App Router; (app) is the authenticated shell
frontend/components/    Feature components + ui/ primitives
frontend/hooks/         React Query hooks, chat streaming
frontend/lib/           Client stores, auth mode, motion tokens
frontend/services/      One module per backend resource
frontend/e2e/           Playwright specs
docs/                   This documentation set + diagrams/
sample_docs/            Test fixtures
infra/ scripts/         Empty placeholders
```

**Where to start reading**, in order: `backend/app/domain/interfaces/` (the nine ports define the
whole system's shape), then `backend/app/core/container.py` (how they get resolved), then
`backend/app/domain/services/chat_service.py` (the most complete flow).

## 3. Adding a provider

Full walkthrough in [BACKEND_GUIDE.md](BACKEND_GUIDE.md) §8. The shape:

1. Implement the interface in `app/providers/<group>/`.
2. Define an error type subclassing the matching domain exception.
3. Wrap SDK failures at the adapter boundary — SDK types must not escape.
4. Add settings to `Settings` and `.env.example`.
5. Add a branch to `_build_*` in `container.py`, raising `ConfigurationError` with an actionable
   message when required settings are blank.
6. Widen the `Literal` on the switch field.
7. Write unit tests against a fake SDK client.

Nothing in `app/domain` changes. If it does, the abstraction is wrong.

## 4. Adding an endpoint

```python
# app/api/v1/documents.py
class ArchiveResponse(BaseModel):
    document_id: str
    archived: bool

@router.post("/{document_id}/archive", response_model=ArchiveResponse)
async def archive_document(
    document_id: str,
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> ArchiveResponse:
    document = await container.doc_metadata.get(document_id)   # raises → 404 automatically
    ...
    await _log_action(container, user_id=current_user.user_id, action="document.archive",
                      resource_id=document_id, detail=f"filename={document.filename}")
    return ArchiveResponse(document_id=document_id, archived=True)
```

Checklist: declare `response_model`; depend on `get_current_user`; let domain exceptions propagate;
audit-log anything security-relevant; add an integration test; then add the client function in
`frontend/services/` and a hook if the UI needs it.

## 5. Adding a page

1. `frontend/app/(app)/<name>/page.tsx` — `"use client"` if it uses hooks.
2. `loading.tsx` with a skeleton matching the real layout.
3. Add to `NAV_ITEMS` in `components/layout/sidebar.tsx`, with `adminOnly: true` if appropriate.
4. Wrap the JSX in `<AdminGuard>` for admin pages (not in the layout — that would lock non-admins
   out of `/chat`).
5. Consider adding an action to `components/command-palette.tsx`.

## 6. Coding standards

### Python

Enforced by `ruff` (rules `E, F, I, UP, B, ASYNC`, line length 100) and `mypy --strict`.

- Full type annotations; `disallow_untyped_defs` is on.
- Modern syntax: `str | None`, `list[str]`, `dict[str, int]`.
- `async def` throughout; no blocking calls in request handlers.
- Keyword-only arguments (`*`) for multi-argument service methods, so call sites stay readable.
- Domain code raises domain exceptions, never `HTTPException`.
- Structured logging: `logger.info("...", extra={"document_id": ...})`.

### TypeScript

- `strict: true`. Avoid `any`; prefer `unknown` plus narrowing.
- Function components; hooks for shared logic.
- `import { m }` from framer-motion, not `motion`.
- Tailwind utilities via `cn()`; use the named typography scales rather than stacking utilities.
- Query keys are arrays and stable: `["documents"]`, `["chat", "sessions", id, "messages"]`.

### Comments

The codebase has a distinct convention worth continuing: **comments explain non-obvious decisions,
not mechanics.** They answer "why is it like this?" — usually because the obvious alternative was
tried and failed.

```python
# Returning null below the threshold is what actually disables it — react-virtual attaches a
# live scroll listener to whatever this returns and re-renders on every scroll tick...
```

Do not add comments that restate the code.

### Commits

Conventional-commit style, matching the existing history:

```
feat(sprint-9): implement JWT authentication and ACL-based security trimming
feat(backend): add request tracing, structured logging, exception handling
fix(chat): correct citation numbering for multi-document answers
docs: add Azure setup guide
```

## 7. Before you push

```bash
cd backend  && uv run ruff check . && uv run mypy app && uv run pytest
cd frontend && npm run lint && npx tsc --noEmit && npm run test
```

There is no CI, so this is the only gate. Run the e2e suite (`npm run test:e2e`, with `./dev.sh`
running) for anything touching auth, chat or documents.

## 8. Debugging

**Is the backend healthy?**

```bash
curl http://localhost:8000/api/v1/health
```

`providers_configured: false` means a `ConfigurationError`; `detail` names the exact variables.

**Trace one request.** Every response carries `x-request-id`, which appears in the matching
structured log line. The UI shows it on error states — start there.

**Check what retrieval returned.** The Search Explorer page runs the same `SearchService` as chat,
with no generation. If chat says it found nothing, search the same phrase and look at the raw
scores.

**Reproduce without the UI.**

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/dev-login \
  -H "Content-Type: application/json" -d '{"email":"admin@example.com"}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s http://localhost:8000/api/v1/documents -H "Authorization: Bearer $TOKEN"
```

**Logs** — `.dev-logs/backend.log` and `.dev-logs/frontend.log` when using `dev.sh`.

More symptom-driven help: [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

## 9. Local stack notes

`dev.sh` starts uvicorn on **8000** and Next.js on **3000**, logging to `.dev-logs/`. It is
Git-Bash-on-Windows specific (it uses `netstat` and `taskkill`). `stop.sh` frees both ports when
Ctrl+C did not.

If something else owns port 8000, run the backend elsewhere and point the proxy at it:

```bash
cd backend && uv run uvicorn app.main:app --reload --port 8001
echo "BACKEND_API_URL=http://localhost:8001" > frontend/.env.local
```

Remember that `next build` bakes that value in — a production build needs rebuilding after a
change, not just a restart.

## 10. Regenerating the diagrams

`docs/diagrams/` holds `.drawio` sources and PNG exports. Edit the `.drawio` files in
[diagrams.net](https://app.diagrams.net) or the desktop app, then re-export:

```bash
cd docs/diagrams
for f in *.drawio; do
  "/c/Program Files/draw.io/draw.io.exe" --export --format png --scale 2 --border 12 \
    --output "${f%.drawio}.png" "$f"
done
```

Keep the PNG in step with its source in the same commit.

## 11. Things to know before changing them

- **`app/domain` must not import SDKs.** A test enforces it.
- **`groups` is required on every retrieval call.** Do not add a default or an unfiltered overload.
- **Changing chunking or the embedding model invalidates the index.** Every document must be
  reindexed; embedding dimensions must match the vector index (Azure AI Search is provisioned at
  1536).
- **`RETRIEVAL_NO_MATCH_THRESHOLD` is provider-specific.** It was tuned against Chroma; retune for
  Azure AI Search.
- **The chat endpoint's SSE contract is two event types**, `token` then a terminal `citations`.
  Clients parse it by hand because `EventSource` cannot send auth headers.
- **`Settings` reads `.env` even under pytest** — see [TESTING.md](TESTING.md) §5.
- **base-ui dropdowns and dialogs animate via CSS**, not framer-motion. Converting them fights the
  primitive's own open/close lifecycle.
- **Client-only features must not imply server persistence** in their copy.

## 12. Where to look next

| Question | Document |
| --- | --- |
| Why is it structured this way? | [ARCHITECTURE.md](ARCHITECTURE.md) |
| What does this endpoint accept? | [API_REFERENCE.md](API_REFERENCE.md) |
| How does a document become answerable? | [DOCUMENT_PIPELINE.md](DOCUMENT_PIPELINE.md) |
| How is a question answered? | [CHAT_PIPELINE.md](CHAT_PIPELINE.md) / [SEARCH_PIPELINE.md](SEARCH_PIPELINE.md) |
| How is access enforced? | [SECURITY.md](SECURITY.md) |
| How do I run it against Azure? | [AZURE_SETUP.md](AZURE_SETUP.md) |
| What is left to do? | [ROADMAP.md](ROADMAP.md) |
