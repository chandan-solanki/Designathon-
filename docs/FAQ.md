# FAQ

Design decisions and their rationale — including the ones that turned out to have real costs.

---

## Architecture

### Why Clean Architecture for a project this size?

Because the requirement was "run offline during development, run on Azure in production", and that
requirement is *structural*. It cannot be satisfied by configuration alone unless the business logic
is genuinely independent of infrastructure.

The concrete payoffs:

- Every feature was built and tested with no cloud account, no quota and no cost.
- Domain services are unit-testable without mocking an SDK — the seams are ordinary abstract base
  classes.
- Azure was adopted one capability at a time, in one sprint, without touching business logic.
- A single test (`test_domain_import_boundary.py`) prevents the whole thing from eroding.

The cost is real: nine interfaces and eighteen adapters is more code than calling SDKs directly, and
tracing a call means one extra hop through an interface. For a system with one deployment target
and no swap requirement, that overhead would not pay for itself.

### Why the provider pattern rather than just environment-specific config?

Configuration can change *values*. It cannot change *behaviour* — and Ollama, OpenAI and Azure
OpenAI have different clients, different auth, different error types and different response shapes.
Something has to absorb that difference. The choice is whether it is `if provider == "azure"`
branches scattered through business logic, or one adapter per provider behind an interface.

The adapter version also gives a clean home for provider-specific error translation, which is what
makes the centralized error handler work: `AzureAISearchServiceError` subclasses `VectorSearchError`
and is mapped to 502 with no per-provider wiring.

### Why is all the logic in FastAPI, with Next.js as a proxy?

The original plan had chat and auth as Next.js Route Handlers calling Azure SDKs directly, to save
a network hop. That was inverted during implementation for one reason that outweighs the hop:
**security trimming must exist in exactly one place.**

Two implementations of "which documents may this user see" — one in Python for ingestion and admin,
one in TypeScript for chat — is two places to get it wrong and two to keep in sync. Every future
change to the access model would need to land in both.

Side benefits: the frontend is replaceable without reimplementing anything, and the browser stays
same-origin with the API, which is why the backend ships no CORS middleware.

### Why not LangChain or LlamaIndex?

The pipeline is genuinely small: embed a query, search with a filter, assemble a prompt, call a
model, parse citation markers. That is a few hundred lines of explicit code.

A framework would have added a dependency, an abstraction layer and a debugging surface — without
removing the work that actually mattered. The two hard parts of this system were **security
filtering inside the vector store** and **citation correctness**, and neither is something a RAG
framework hands you. Frameworks also tend to own the prompt, which is precisely the thing you most
want to control when grounding is the requirement.

For a system needing many loader types, agents and tool use, that calculus changes.

### Why is the domain layer forbidden from importing SDKs?

It is the boundary that makes everything else true. The moment a domain service imports an Azure
client, the provider abstraction is decorative — the service can no longer be tested without that
SDK, and swapping providers becomes a code change.

Stating the rule is not enough; rules erode. `test_domain_import_boundary.py` asserts it, so the
erosion fails a test rather than being noticed a year later.

---

## Retrieval and security

### How does security trimming actually work?

Three parts:

1. **Tags at upload.** Every document requires at least one ACL tag. `ChunkingService` copies
   `acl_tags` onto every chunk, so the tags live *inside* the vector store — no join back to
   metadata at query time.
2. **Groups become a filter.** `build_filter(groups)` produces a `SecurityFilter` with "any tag
   overlap" semantics. One definition, shared by every vector store adapter, so behaviour cannot
   drift between local and Azure.
3. **The filter is enforced inside the adapter, before `top_k` is applied.** Azure AI Search uses
   `PRE_FILTER`, so unauthorized chunks never enter the kNN candidate set. Chroma cannot express
   that natively — its metadata must be scalar and its `where` operators cannot intersect a CSV
   field with a list — so it over-fetches `max(top_k * 20, 50)` candidates and filters them in
   Python. Either way, `top_k` is counted *after* filtering.

### Why not just filter the results afterwards?

Meaning: retrieve exactly `top_k`, then drop what the user may not see. That is what both adapters
avoid, and it is wrong in two ways.

**It degrades quality silently.** Ask for 5 results, retrieve 5, discard 4 as unauthorized, return
1. The user gets a worse answer with no indication why.

**It leaks.** Result counts and scores would vary with the content of documents the user cannot
read. Narrow channels, but real ones.

Applying the filter first — or, on Chroma, over-fetching by 20× before filtering — makes `top_k`
mean "the 5 best chunks *this user may see*", the only definition that is both correct and safe.

The honest caveat: under Chroma, unauthorized chunks *are* fetched and scored in-process before
being discarded. Nothing unauthorized reaches the caller, but the "never even retrieved" property
belongs to the Azure adapter specifically.

### How do you know retrieval can't be called without an access check?

Because there is no signature that permits it:

```python
async def search(self, query: str, groups: list[str], top_k: int | None = None) -> list[SearchResult]:
```

`groups` is required, with no default and no unfiltered overload anywhere in the codebase. A call
site that has not established who the caller is cannot construct a valid call. That makes the
mistake unrepresentable rather than merely discouraged — which is a much stronger guarantee than a
convention or a code review checklist.

### Why does an unauthorized user get "not found" instead of "access denied"?

Because "access denied" confirms that a matching document exists. That is exactly the fact the ACL
is meant to conceal. Someone probing "what does the executive compensation policy say?" learns
something real from a 403 that they do not learn from an empty result.

The trade-off is genuine: a legitimately confused user cannot distinguish "not uploaded" from "not
for you". The audit log is the intended resolution — an administrator can see the query and confirm.

### Why is there a relevance threshold?

Vector search always returns its `top_k` nearest neighbours, however far away they are. Ask "hi"
against a corpus of IT policies and you get five chunks — the least irrelevant ones. Without a
floor, the model is handed unrelated context and asked to answer from it.

The threshold turns that into an empty list, which flows into the no-answer path: zero chunks means
the fixed response, and the model is never called. One number prevents the most common failure mode
in naive RAG.

It is provider-specific and must be retuned when the vector store changes — a badly set threshold
shows up as either constant "I couldn't find that" or confidently irrelevant answers.

### Why is hybrid search provisioned but not used?

The Azure index is created with searchable text fields and a semantic configuration, but queries are
pure vector kNN. The reason is structural: `VectorSearchService.search()` receives only a query
*embedding*, never the original text — so there is nothing for BM25 or the semantic reranker to
work with.

Enabling it means widening the interface to carry the query string, which touches the domain layer
and every adapter. It is documented in the adapter's own docstring and tracked in
[ROADMAP.md](ROADMAP.md) rather than quietly left as an unfulfilled implication.

---

## Chat and generation

### Why call the model twice for a follow-up question?

"What about managers?" is meaningless to a vector search. Embedded on its own it retrieves nothing
useful, because the subject is in the previous turn. So a rewrite call turns it into "What does the
remote work policy say about managers?" for retrieval.

Two rules keep the cost contained. Only retrieval sees the rewritten query — history, the answer
prompt, the transcript and the session title keep the user's actual words. And rewriting is
best-effort: any failure falls back to the original message rather than failing the turn.

The cost is honest: a follow-up costs two model round trips. On a slow local model that is
noticeable.

### Is it actually streaming?

No — and that is deliberate. `ChatService` calls `complete()`, and the SSE endpoint replays the
finished string in 40-character slices.

Citations are derived from the completed answer: only after the full text exists is it known which
`[n]` markers were used. Streaming raw tokens would mean either emitting citations before knowing
which are real, or showing inline markers that might never resolve to a source.

**The cost is real: there is no first-token latency benefit.** The user waits for the whole
generation. If that trade changes, the SSE contract already supports switching — stream `token`
events live while buffering, then emit the terminal `citations` event.

### Why does the client pace the reveal itself?

Because the backend replays with no pacing, so over localhost the entire answer arrives in one
burst. The client reveals 3 characters every 15 ms to make it readable. Settings exposes a
multiplier, including `instant` to disable it.

This is added latency for perceived smoothness, not hidden latency — worth being clear about.

### Why not call the model when nothing is retrieved?

There is nothing it could add. With no context, the only correct answer is the fallback sentence,
and asking anyway costs latency and creates hallucination risk for zero benefit. The same sentence
is what the prompt instructs the model to produce in that situation, so both paths converge on
identical text.

### Why do citations only appear if the answer cites them?

Retrieving a chunk is not evidence the model used it. A chunk can clear the threshold and still be
unrelated; the model may correctly answer "I couldn't find that information" while five chunks sit
in the context. Listing those as Sources would falsely imply the answer was grounded in them.

The filter can only narrow: citation numbers come from the same positional enumeration the prompt
used, so a citation can never point at a document that was not retrieved, and a hallucinated `[9]`
against 5 chunks simply matches nothing.

### Why 650-token chunks with 100-token overlap?

Chunk size is the highest-leverage retrieval parameter. Smaller chunks retrieve more precisely but
split answers across boundaries; larger chunks carry more context but dilute the embedding — a
2000-token chunk's vector is an average of several topics — and cost more prompt tokens per hit.
650 sits near the middle of the 500–800 range committed to up front.

The overlap exists so a sentence on a window boundary appears intact in one of the two chunks rather
than being split and made unretrievable.

**The more important choice is section-aware splitting.** Chunks never cross a heading boundary, so
every retrieved chunk is internally coherent and attributable to one section — which is what makes
"page 2, Password Policy" a meaningful citation.

---

## Authentication

### Why is there a mock login at all?

The tenant this was built against does not permit creating internal users or assigning custom
security groups. Demonstrating security trimming requires several users in different groups — that
is the entire feature — so it could not be shown with real accounts.

`MockIdentityProvider` seeds four personas behind the same `IdentityProvider` interface as Entra.
The Entra implementation is complete and covered by tests; switching is one environment variable.

It is an environmental constraint, not technical debt. It is also a genuine security risk if left
enabled outside a developer machine, which is why [SECURITY.md](SECURITY.md) says so directly.

### Why store the ID token rather than the access token?

Because the backend validates `audience = AZURE_CLIENT_ID`, and only the ID token carries that
audience. The access token acquired for `User.Read` is audienced for **Microsoft Graph** and would
fail validation.

This is correct here specifically because the API and the client are the same app registration with
no separately exposed API scope. If a custom scope (`api://{client-id}/access_as_user`) were exposed
and requested, an access token audienced for it would be the more conventional choice.

`User.Read` is requested only because MSAL requires at least one scope and it needs no admin
consent. It is never sent to our backend.

### Why is the JWT in localStorage rather than an HttpOnly cookie?

A deliberate simplification with a real cost. `localStorage` is readable by any script on the
origin, so it is vulnerable to XSS. An `HttpOnly` cookie would remove that, at the price of CSRF
protection and a different login flow.

Listed as a production hardening item in [SECURITY.md](SECURITY.md) rather than presented as the
right long-term answer.

---

## Data and infrastructure

### Why SQLite locally and Cosmos DB on Azure?

SQLite needs no server, no container and no account — `uv sync` and run. Cosmos is the managed
equivalent in the target cloud. Both sit behind the same three repository interfaces, and the
contracts are identical down to "`get()` raises `DocumentNotFoundError`, `delete()` is a no-op for
an unknown ID", so a caller cannot tell them apart.

### Why do the three repositories share one switch?

They share a connection — one `async_sessionmaker` for SQLite, one `CosmosClient` for Cosmos.
Splitting them would mean maintaining several connections to the same store for no benefit, since
there is no realistic scenario where chat history lives in Cosmos while audit logs live in SQLite.

### Why are ACL tags copied onto every chunk instead of joined from the document?

Because filtering has to happen *inside* the vector query. A join back to document metadata at query
time would mean either post-filtering (wrong, see above) or a second round trip per query. Copying
the tags denormalizes deliberately, and the cost — retagging a document requires reindexing it — is
acceptable because retagging is rare and retrieval is constant.

### Why does the app start even when it is misconfigured?

Because a container that crash-loops tells you nothing. `create_app()` catches `ConfigurationError`,
starts anyway, and reports the exact missing variables through `GET /api/v1/health`, while
provider-backed routes return 503.

The result: a single unauthenticated HTTP call diagnoses any configuration problem — which is far
more useful than reading pod logs. That is why `/health` returns 200 even when unhealthy; a
readiness probe should check `providers_configured` in the body, not the status code.

### Why is ingestion synchronous?

So the response carries the real outcome — `indexed` or `failed` — rather than an acknowledgement
the user has to poll for. The user finds out immediately if their scanned PDF cannot be read.

**It is also the main scaling limit.** A large document with OCR can approach a gateway timeout.
Moving `_run_pipeline` behind a queue is the known next step, and it would not change the API
contract, because the status model already supports polling.

### Why is there no infrastructure-as-code?

There is not a good reason — it is unfinished work, not a decision. Azure resources were created
manually through the portal, `infra/` contains only a `.gitkeep`, and the application has never been
deployed. It is item 3 in [ROADMAP.md](ROADMAP.md) §4.

### Why are conversation rename, pin and delete browser-only?

Because the backend has no endpoints for them, and the sprint that added the features did not extend
the API. They live in `localStorage`, scoped per user so several personas on one browser stay
separate.

The important part is that **the UI does not pretend otherwise**: the delete dialog says the
conversation is removed "from your conversation list on this device" and that it remains on the
server. A client-side feature that implies server persistence is a bug; one that discloses its scope
is a reasonable interim.

---

## Testing and quality

### Why are ten tests failing?

`Settings` hardcodes `env_file=".env"`, so pydantic-settings reads the real `backend/.env` even under
pytest. On a machine configured for Azure, tests asserting local providers — and tests asserting
`ConfigurationError` when Azure settings are missing — both fail.

It is a test-isolation defect, not a product bug: on a clean checkout with `.env` copied from
`.env.example`, the suite is green. The fix is to make the env-file source injectable. It is
documented in [TESTING.md](TESTING.md) §5 rather than left for someone to rediscover — a suite
that is red for a known reason trains people to ignore it, which is the real cost.

### Why is there no CI?

Unfinished work. Every check is currently manual:

```bash
cd backend  && uv run ruff check . && uv run mypy app && uv run pytest
cd frontend && npm run lint && npx tsc --noEmit && npm run test
```

### Why no test coverage measurement?

No coverage tooling is configured on either side. Coverage percentage was not the metric being
optimized — specific high-value assertions were, such as the security-trimming end-to-end test and
the domain import boundary test. That said, having no number at all is a gap, not a philosophy.

---

## Honest limitations

### What is genuinely not production ready?

Two things block a real deployment, both documented rather than hidden:

1. **Authorization is enforced at retrieval, not at the resource endpoints.** The audit log is
   readable by any authenticated user, and any authenticated user can delete or reindex any
   document. `UnauthorizedDocumentAccessError` is defined and mapped to 403 — and never raised.
   *(SECURITY.md §7)*
2. **No deployment automation.** No Dockerfile, no IaC, no CI, and the app has never been deployed.

Plus: no rate limiting, no telemetry instrumentation, no database migrations, no audit-log
retention.

### What would you do differently?

Enforce authorization at the endpoint layer from the start. The exception type and its 403 mapping
exist and are unused, which shows the need was anticipated and deferred — and deferring it was the
wrong call, because "the retrieval path is secure but the management API isn't" is a confusing thing
to hand someone.

Second, fix the settings-loading defect immediately rather than documenting around it.

### Why document the gaps so prominently?

Because this documentation exists to hand the project to another team. A security gap that a
maintainer discovers by reading the code — after assuming the documentation was complete — is worse
than one stated on the first page of [SECURITY.md](SECURITY.md).

Documentation that only describes what works is a sales document. This is meant to be a handover.
