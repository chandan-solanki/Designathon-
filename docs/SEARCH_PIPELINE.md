# Search Pipeline

How a question becomes a set of ranked, access-checked excerpts.

---

## 1. The pipeline

```
User question
  ↓
Query rewrite            (chat only, and only when history exists — see CHAT_PIPELINE.md)
  ↓
Embedding                EmbeddingService.embed([query]) → vector
  ↓
Security filter          build_filter(user.groups) → SecurityFilter
  ↓
Vector search            ACL enforced inside the adapter (see §4), then ranking
  ↓
Threshold                drop score < RETRIEVAL_NO_MATCH_THRESHOLD
  ↓
Retrieved chunks         list[SearchResult]
  ↓
Prompt builder           numbered [1]..[n] context block      ┐
  ↓                                                            │ chat only
LLM                      grounded answer with [n] markers      │
  ↓                                                            │
Citation builder         only the [n] the answer actually used ┘
  ↓
Response
```

`POST /api/v1/search` stops at "Retrieved chunks". `POST /api/v1/chat` continues through
generation. Both use the same `SearchService`, so what the Search Explorer shows is exactly what
chat retrieves.

Implementation: `app/domain/services/search_service.py` — 60 lines, depending only on
`EmbeddingService`, `VectorSearchService` and `security_filter_builder`.

## 2. `SearchService.search()`

```python
async def search(self, query: str, groups: list[str], top_k: int | None = None) -> list[SearchResult]:
    effective_top_k = top_k if top_k is not None else self._default_top_k

    [query_embedding] = await self._embedding.embed([query])
    acl_filter = build_filter(groups)
    candidates = await self._vector_search.search(
        query_embedding=query_embedding, acl_filter=acl_filter, top_k=effective_top_k
    )
    return [result for result in candidates if result.score >= self._no_match_threshold]
```

Four things are worth pointing at in this signature:

- **`groups` is required and positional.** Not optional, not defaulted to `None`, with no
  unfiltered variant anywhere. A call site that has not established who the user is cannot compile
  a valid call. That is what makes "we forgot to security-trim" unrepresentable rather than merely
  discouraged.
- **The query is embedded with the same model as the chunks**, because the vector store compares
  them directly. Changing the embedding model invalidates the index.
- **`top_k` is applied inside the vector store, after the ACL filter.** Order matters — see §4.
- **Threshold filtering happens last**, in the domain layer, so it applies identically to every
  vector store adapter.

## 3. Building the security filter

```python
def build_filter(groups: list[str]) -> SecurityFilter:
    return SecurityFilter(any_of_tags=list(groups))
```

One function, one shape. `SecurityFilter` is provider-agnostic; every vector store adapter
translates it into its own syntax but all implement the same **"any tag overlap"** semantics: a
chunk is visible when at least one of the user's groups appears in the chunk's `acl_tags`.

Copying the list rather than passing the caller's reference prevents an adapter from mutating the
`UserContext`'s groups — the kind of aliasing bug that would be extremely hard to trace.

| Adapter | Translation |
| --- | --- |
| `ChromaVectorSearchService` | Application-side post-filter over an over-fetched candidate set (see §4) |
| `AzureAISearchService` | OData: `acl_tags/any(t: search.in(t, 'HR,AllEmployees', ','))`, applied as a pre-filter |

An empty group list matches nothing in both adapters. `AzureAISearchService` short-circuits it
before making a network call — a request that cannot match anything is answered locally.

## 4. How the filter is enforced

The two adapters reach the same guarantee by different mechanisms, and the difference is worth
being precise about.

**Azure AI Search — a genuine pre-filter.** `vector_filter_mode=VectorFilterMode.PRE_FILTER` makes
Azure apply the ACL filter *before* the k-nearest-neighbour search. Unauthorized chunks are excluded
from the candidate set entirely — never fetched, never scored, never ranked.

**Chroma — an over-fetch plus an application-side post-filter.** Chroma metadata values must be
scalar, so `acl_tags` is stored as a comma-joined string, and Chroma's `where` operators
(`$eq`, `$in`, …) cannot express "does this CSV field intersect this list of groups". The adapter
therefore queries for `max(top_k * 20, 50)` candidates and filters them in Python
(`_has_any_overlap`), taking the first `top_k` that survive.

**What is identical either way:** unauthorized chunks never reach the caller, never enter a prompt,
and `top_k` is applied *after* filtering — so both adapters return "the best `top_k` chunks this
user may see" rather than a short list.

**What differs:** under Chroma, unauthorized chunks *are* fetched and scored inside the process
before being discarded. That is acceptable for a local development store, and it is why the Azure
adapter is the one that matters for a production security argument.

The naive alternative — retrieve exactly `top_k`, then drop what the user may not see — is what
both adapters avoid, and it is broken in two ways:

1. **Wrong result counts.** Ask for 5, retrieve 5, discard 4 as unauthorized, return 1. The user
   silently gets worse answers with no indication why.
2. **It leaks.** Result counts and scores would vary with the content of documents the user cannot
   read. That is an information channel, however narrow.

The over-fetch factor is what protects Chroma from the first problem: 20× `top_k` candidates make
it very unlikely that filtering leaves fewer than `top_k` authorized results.

## 5. The relevance threshold

```python
results = [result for result in candidates if result.score >= self._no_match_threshold]
```

Vector search always returns its `top_k` nearest neighbours, however far away they are. Ask "hi"
against a corpus of IT policies and you still get five chunks back — they are simply the least
irrelevant ones. Without a floor, the model would be handed unrelated context and asked to answer
from it.

`RETRIEVAL_NO_MATCH_THRESHOLD` (default `0.50` in `Settings`; `backend/.env.example` ships `0.35`)
turns that into an empty list, which flows naturally into the no-answer path: `ChatService` sees
zero chunks and returns the fixed sentence without calling the model at all.

> **The threshold is provider-specific and must be retuned.** It was tuned against Chroma's cosine
> similarity. Azure AI Search's `@search.score` for a pure-vector query is on a similar
> `[0,1]` cosine scale but is not guaranteed identical. Retune empirically against real traffic
> before trusting it in production. The symptom of a badly-set threshold is either constant
> "I couldn't find that information" (too high) or confidently irrelevant answers (too low).

## 6. What comes back

```python
class SearchResult(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    text: str
    score: float
    page: int | None = None
    section: str | None = None
```

Results arrive already ranked by the vector store. `page` and `section` come from chunking and are
what make a citation specific enough to verify — "page 2, Password Policy" rather than just a
filename.

The API maps `page → page_number` and `section → section_heading`.

## 7. Hybrid search — current state

The `VectorSearchService` docstring describes Azure AI Search as "native hybrid + semantic
reranker", and `AzureAISearchService` provisions an index that supports it: `text` and
`document_name` are searchable fields, and a semantic configuration is created.

**But the current query is pure vector kNN.** `AzureAISearchService.search()` passes
`search_text=None`. The reason is structural: `VectorSearchService.search()` receives only a query
*embedding*, never the original query string, so there is no text for BM25 or the semantic
reranker to use. Enabling true hybrid ranking requires widening the interface to carry the query
text, which touches the domain layer.

This is a real, deliberate limitation, documented in the adapter's own docstring. See
[ROADMAP.md](ROADMAP.md) for where it sits.

The local `ChromaVectorSearchService` is likewise pure vector search.

## 8. Search Explorer

`POST /api/v1/search` exposes the pipeline without generation, which is genuinely useful:

- Verify a document was chunked and indexed the way you expected.
- See raw scores, to calibrate `RETRIEVAL_NO_MATCH_THRESHOLD`.
- Demonstrate security trimming directly — sign in as two personas, run the same query, compare.

The Search page adds client-side conveniences on top of the returned page of results: filtering by
document or page and re-sorting. These narrow what already came back; they do **not** issue a
filtered retrieval, because the API takes no such parameters.

## 9. Auditing

Every search appends an `AuditEntry`:

```python
AuditEntry(
    action="search.query",
    user_id=current_user.user_id,
    query=request.query,
    retrieved_chunk_ids=[r.chunk_id for r in results],
    detail=f"top_k={request.top_k} result_count={len(results)}",
    latency_ms=latency_ms,
)
```

Recording `retrieved_chunk_ids` means an auditor can reconstruct exactly what was surfaced to whom,
which is the evidence needed to demonstrate that trimming worked.

## 10. Failure modes

| Failure | Result |
| --- | --- |
| Embedding provider down | `502` with the concrete provider error class |
| Vector store unreachable | `502 VectorSearchError` subclass |
| Container not built | `503 ProviderUnavailableError` |
| Query blank or > 2000 characters | `422 ValidationError` |
| Nothing above threshold | `200` with `results: []` |
| Matching content exists but is tagged for other groups | `200` with `results: []` |

The last two are deliberately indistinguishable. Returning a distinct "access denied" would confirm
that a matching document exists — which is exactly the fact the ACL is meant to hide.
