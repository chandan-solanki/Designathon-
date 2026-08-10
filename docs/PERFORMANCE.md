# Performance

Where time and cost go, what has been optimized, and what has not.

> No load testing or profiling has been done. This documents the design decisions and their
> reasoning, not measured benchmarks. Latency figures below are observed during development on a
> developer machine, not results from a controlled test.

---

## 1. Embedding cache

`EmbeddingCache` (`app/providers/local/_embedding_cache.py`) is an **in-memory**, SHA-256
content-keyed `OrderedDict` with LRU eviction bounded to `_MAX_ENTRIES = 20_000` (~a few tens of MB
at 1536-dimension vectors). It avoids a second API call for text already embedded **in the same
process**.

Two limits matter more than the mechanism:

**It is wired into two of the three embedding adapters.** `OpenAIEmbeddingService` and
`AzureOpenAIEmbeddingService` construct one; `OllamaEmbeddingService` does not. Since
`backend/.env.example` ships `PROVIDER_EMBEDDING=ollama`, **the default local stack does no
embedding caching at all** — which is defensible, since a local Ollama call costs no money and no
quota, but it means the cache is an Azure/OpenAI optimization rather than a general one.

**It does not survive a restart.** Nothing is persisted, so the "reindex an unchanged document"
win only applies when the reindex happens in the same process as the original ingestion. Across a
restart it is a cold cache.

It does not help retrieval in any case — every distinct user query is a cache miss by definition.

Note also that entries are keyed by text alone, not by model, so a single process must not reuse
one cache instance across two different embedding models.

## 2. Chunking

```python
_TARGET_CHUNK_TOKENS = 650
_MAX_CHUNK_TOKENS = 800
_OVERLAP_TOKENS = 100
```

Chunk size is the highest-leverage retrieval parameter, and it is a genuine trade-off:

- **Smaller chunks** → more precise retrieval, but more of them, and a higher chance of splitting an
  answer across a boundary.
- **Larger chunks** → more context per hit, but diluted embeddings (a 2000-token chunk's vector is
  an average of several topics) and more prompt tokens per retrieved result.

650 tokens sits near the middle and matches the ~500–800 range this project committed to up front.

**The overlap is not redundancy for its own sake** — it exists so a sentence sitting on a window
boundary still appears intact in one of the two chunks, rather than being split and made
unretrievable. The cost is ~15% more chunks (100 overlap on a 550-token stride).

**Section-aware splitting is the more important choice.** Chunks never cross a heading boundary, so
a retrieved chunk is always internally coherent and attributable to one section — which is what
makes "page 2, Password Policy" a meaningful citation rather than a rough pointer.

Prompt cost follows directly: `RETRIEVAL_TOP_K` (5) × ~650 tokens ≈ 3250 tokens of context per
chat turn, plus history (capped at `HISTORY_TOKEN_BUDGET`, 2000) and the system prompt.

## 3. Retrieval

**Pre-filtering is a performance property as well as a security one.** Because
`vector_filter_mode=PRE_FILTER` excludes unauthorized chunks before the kNN search, the search runs
over a smaller candidate set and returns exactly `top_k` results the user can actually use. The
post-filter alternative would both waste search work and silently return fewer results than
requested.

`RETRIEVAL_TOP_K = 5` is a direct cost lever: every retrieved chunk enters the prompt, so raising it
raises token cost per turn linearly.

`RETRIEVAL_NO_MATCH_THRESHOLD` prevents the worst case — irrelevant chunks entering the prompt and
being paid for — and enables the largest saving available: when nothing clears the threshold,
**the LLM is never called at all**.

Retrieval touches only the vector store. Document metadata is never joined at query time, which is
why `acl_tags` is denormalized onto every chunk.

## 4. LLM calls

The largest latency component by a wide margin.

| Turn | Model calls |
| --- | --- |
| First message in a conversation | 1 (answer) |
| Any turn with history | **2** (rewrite + answer) |
| Retrieval found nothing | **0** |

The rewrite call is the least obvious cost in the system: it doubles the number of model round
trips on every follow-up. It buys correct retrieval for pronoun-laden follow-ups, which is worth it,
but it is not free — and it is best-effort, so a failure degrades to the original message rather
than failing the turn.

Observed generation latency during development: 30–90 seconds with `qwen2.5:3b` on CPU; a few
seconds with Azure OpenAI. That gap is the main reason the local stack exists for development
rather than demonstration.

History is capped twice — `HISTORY_MAX_TURNS` (10) bounds the query, `HISTORY_TOKEN_BUDGET` (2000)
bounds the prompt — so prompt size cannot grow without limit as a conversation gets long.

## 5. Streaming

**There is no first-token latency benefit.** `ChatService` calls `complete()`, not
`stream_complete()`; the SSE endpoint replays a finished string in 40-character slices.

This is a deliberate trade for citation correctness: citations are derived from the completed answer,
so streaming raw tokens would mean emitting citations before knowing which are real. The cost is
that the user waits for the full generation before seeing anything — most noticeable on the slow
local model.

The client adds its own pacing (`REVEAL_CHUNK_SIZE = 3` characters every `REVEAL_INTERVAL_MS = 15`),
because over localhost the whole answer otherwise arrives in one burst. Settings exposes a
multiplier (`slow: 2`, `normal: 1`, `fast: 0.4`, `instant: 0`).

Note that reveal pacing is *added* latency, not hidden latency — perceived responsiveness, not
throughput. `instant` removes it.

If genuine streaming becomes a requirement, the SSE contract already supports it: stream `token`
events live while buffering the text, then emit the terminal `citations` event once the answer is
complete.

## 6. Ingestion

Synchronous, inside the request. The trade is deliberate — the response carries the real outcome
(`indexed` or `failed`) rather than an acknowledgement — but it is **the main scaling limit**.

Cost profile for one document: parse (Document Intelligence is per-page and the slowest step on
scans) → chunk (fast, local tiktoken) → embed (one batched call for all chunks) → index (one batched
write).

Embedding all chunks in a single call is the significant optimization: the alternative, one call per
chunk, would multiply round trips by the chunk count.

The natural next step is moving `_run_pipeline` behind a queue. The status model already supports it
— clients poll `GET /documents` and the states are already persisted — so it would not change the
API contract.

## 7. Frontend

**Query caching.** React Query defaults to `staleTime: 30_000`, `retry: 1`,
`refetchOnWindowFocus: false` — tuned for data that changes on user action rather than continuously.
Per-hook overrides where the access pattern differs: session messages use a 5-minute stale time
(history is append-only), health polls every 20 seconds with `retry: 0`, and audit log listing uses
`keepPreviousData` so "Load more" does not flash empty.

**Conditional polling.** `useDocuments` polls every 3 seconds **only while** a document is in a
non-terminal status, and stops entirely once everything is `indexed` or `failed`. An unconditional
poll would keep the backend busy on an idle Documents page.

**Conditional virtualization.** The sidebar's conversation list uses `@tanstack/react-virtual` only
above 40 rows:

```ts
getScrollElement: () => (shouldVirtualize ? listParentRef.current : null),
```

Returning `null` below the threshold is what actually disables it — react-virtual attaches a live
scroll listener to whatever that returns and re-renders on every scroll tick. Handing it the real
ref unconditionally re-rendered the entire sidebar dozens of times a second for a list that did not
need virtualizing.

**Code splitting.** `react-markdown` + `rehype-highlight` + `highlight.js` is one of the heaviest
leaves in the bundle and is dynamically imported by the message bubble, so a user who never opens
chat never downloads it. Both recharts dashboard charts are dynamically imported with `ssr: false`.

**Memoization.** `MessageBubble`, `ChunkCard` and `ConversationRow` are `memo`-wrapped — they render
in lists and re-render on every parent state change otherwise. During streaming the message list
re-renders roughly every 15 ms, which makes this load-bearing rather than decorative.

**Markdown re-parsing during streaming is a known inefficiency.** `content` grows by three
characters per tick and react-markdown re-parses the entire string each time. It is acceptable for
answer-length text; it would not be for very long documents.

## 8. Motion

Animation was added deliberately without regressing streaming performance:

- `LazyMotion` with `domMax`, importing `m` rather than `motion`, so the full animation bundle is
  not loaded eagerly.
- Message bubble entrance animations are **mount-only** — `initial` is captured once, so the ~15 ms
  content ticks update text in place without replaying the entrance.
- Page transitions are suppressed entirely while chat is streaming
  (`lib/streaming-status.ts`).
- Dropdowns and dialogs animate via CSS (`tw-animate-css` on base-ui `data-open`/`data-closed`)
  rather than JavaScript.
- `prefers-reduced-motion` is honoured by `MotionConfig reducedMotion="user"` plus a global CSS
  media query for the CSS-driven animations it cannot reach.

## 9. Database

**SQLite** — indexes match the access patterns: `chat_sessions.user_id`, `chat_messages.session_id`
and `created_at`, `audit_log.user_id` and `timestamp`. JSON columns hold values that are read and
written whole and never queried by element, so no join tables are involved.

**Cosmos** — partition keys were chosen from real query patterns: `/user_id` on `chat_sessions`
makes "list my sessions" single-partition; `/session_id` on `chat_messages` keeps one conversation
in one partition so history reads never fan out; `/id` on `documents` matches ID-only lookup.

The one to watch is `audit_log` (`/user_id`): a heavily-skewed single user creates a hot partition,
and the **unfiltered admin listing is cross-partition** and gets more expensive as the log grows —
with no retention policy to bound it. A TTL is the natural fix.

## 10. Reliability affecting latency

Ollama providers retry three times with exponential backoff (0.5 s base). Transient failures
self-heal at the cost of latency on the failing request. Unit-constructed providers default to no
retry, so tests do not pay for it.

## 11. What has not been done

- **No load testing, no profiling, no benchmarks.** Everything above is design reasoning.
- **No background ingestion** — the main scaling limit.
- **No genuine token streaming** — no first-token latency benefit.
- **No caching of retrieval results** — an identical repeated query re-embeds and re-searches.
  Deliberate, since cached results would need to be keyed by user groups to stay safe.
- **No pagination on `GET /documents`** — the full list is returned and paged client-side.
- **No index tuning** — HNSW parameters and Cosmos RU/s are at defaults.
- **No response compression** configured.
- **Application Insights is not instrumented**, so there is no production telemetry to reason from.

## 12. If it needs to be faster

In the order most likely to matter:

1. **Use Azure OpenAI rather than the local model.** The single largest latency change available.
2. **Move ingestion to a queue.** Removes the synchronous-request ceiling.
3. **Skip the rewrite call on the first turn** — already done; verify it is not firing when history
   is empty.
4. **Tune `RETRIEVAL_TOP_K` down** if answers do not need five chunks. Linear prompt-token saving.
5. **Implement genuine token streaming** if perceived latency matters more than citation-before-text
   ordering.
6. **Add a Cosmos TTL on `audit_log`** to bound its growth and query cost.
