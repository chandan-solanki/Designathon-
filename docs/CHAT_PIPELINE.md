# Chat Pipeline

One conversational turn, end to end.

![Chat sequence](diagrams/chat-sequence.png)
*Source: [`diagrams/chat-sequence.drawio`](diagrams/chat-sequence.drawio)*

---

## 1. Overview

`ChatService.handle_message()` (`app/domain/services/chat_service.py`) runs every turn:

1. Ensure the session exists (and title it, on the first turn).
2. Load recent history and trim it to the token budget.
3. If history exists, rewrite the message into a standalone query — **for retrieval only**.
4. Retrieve chunks via `SearchService`, security-trimmed by the caller's groups.
5. If nothing was retrieved, return the fixed no-answer sentence **without calling the model**.
6. Otherwise build the prompt and generate the answer.
7. Derive citations from the `[n]` markers the answer actually used.
8. Persist both turns, append an audit entry, return `ChatAnswer`.

The router then streams that finished answer as SSE.

## 2. Sessions

Sessions are server-side and scoped to a user.

```python
await self._chat_history.ensure_session(session_id, user_id, title=_derive_title(message))
```

- `POST /api/v1/chat` without a `session_id` generates a UUID; the client learns it from the
  terminal `citations` event.
- `ensure_session` is idempotent: it creates the row on the first turn and touches `updated_at`
  afterwards.
- **Title is fixed by the opening message** — the user's original text, trimmed to 60 characters
  with an ellipsis. A later call with a different title never overwrites it, so a conversation does
  not rename itself as it goes.

`GET /api/v1/chat/sessions/{id}/messages` verifies the caller owns the session and otherwise
raises `ConversationNotFoundError` (404) — the same response as for a genuinely unknown session, so
the two cannot be distinguished.

> There is no API to rename, delete or create a session directly. The rename/pin/delete/duplicate
> actions in the UI are browser-local (`lib/conversation-overlay.ts`), and the UI says so.

## 3. History and trimming

```python
recent = await self._chat_history.get_recent(session_id, limit=self._history_max_turns)
return self._trim_to_token_budget(recent)
```

Two independent limits:

- **`HISTORY_MAX_TURNS`** (default 10) — a count cap applied in the repository query.
- **`HISTORY_TOKEN_BUDGET`** (default 2000) — a token cap applied afterwards, dropping messages
  oldest-first until the total fits, counted with tiktoken `cl100k_base`.

Both are needed: ten short turns are cheap, but ten turns each containing a pasted policy
paragraph would blow the context window. The count cap bounds the query; the token cap bounds the
prompt.

Trimming is oldest-first because recent turns carry the pronouns and references the current
message depends on.

## 4. Query rewriting

The problem: "What about managers?" is meaningless to a vector search. Embedded on its own it
retrieves nothing useful, because the subject lives in the previous turn.

```python
rewritten_query = (
    await self._rewrite_query(history=history, latest_message=message) if history else message
)
```

The rewrite prompt is separate from the answer prompt, contains no retrieved context, and
instructs the model to output only the rewritten question:

> Given the conversation history below and the user's latest message, rewrite the latest message
> into a fully standalone question that can be understood with no conversation context at all.
> Resolve pronouns and implicit references — for example, after a question about "the remote work
> policy", the follow-up "What about managers?" becomes "What does the remote work policy say
> about managers?". If the latest message is already standalone, output it unchanged. Output ONLY
> the rewritten question text: no explanation, no answer to the question, no quotation marks, no
> preamble.

Two rules govern its use:

**Only retrieval sees the rewritten query.** The answer prompt, the persisted transcript, the
session title and the UI all carry the user's original words. The model already receives full
history for context and should respond to what was actually asked. The rewritten form is recorded
separately in the audit log (`rewritten_query`) for traceability.

**Rewriting is best-effort.** It is an optimization, not a dependency:

```python
try:
    rewritten = await self._llm.complete(prompt)
except Exception as exc:            # broad on purpose
    logger.warning("Query rewrite failed, falling back to the original message: %s", exc)
    return latest_message
cleaned = rewritten.strip()
return cleaned if cleaned else latest_message
```

A timeout, a connection error or a blank response degrades to the original message rather than
failing the turn. The broad catch is correct here rather than sloppy: `LLMService` is
provider-agnostic, so the exception types a concrete provider might raise are not enumerable at
this layer.

Note the cost: on a conversation with history, a turn makes **two** model calls.

## 5. Prompt construction

`PromptBuilder.build()` produces `[system, *history, user]`.

The system message is the grounding contract:

> You are an enterprise knowledge assistant. Answer the user's question using ONLY the numbered
> context excerpts below, retrieved from the organization's indexed documents. Never use outside
> knowledge, and never invent or hallucinate facts that are not present in the context. Cite every
> claim inline with the matching [n] marker from the context below. If the answer is not present in
> the context, respond with exactly: "I couldn't find that information in the uploaded documents."

Followed by the numbered context:

```
Context:
[1] (it_security_policy.pdf, page 2, Password Policy): Passwords must be at least 14 characters…
[2] (remote_work_policy.docx, Eligibility): Employees may work remotely up to three days…
```

Each excerpt is formatted as `[n] (document_name, page N, section): text`. Numbering is
`enumerate(chunks, start=1)` — **positional and gapless** — which is what makes a `[n]` in the
answer map unambiguously back to the chunk at that position. Giving the model the source name and
location in-line also lets it attribute naturally.

With no chunks the context block becomes `Context: (no relevant documents were retrieved)`, though
in practice that prompt is never sent — see §7.

## 6. Generation and the streaming decision

```python
answer = await self._llm.complete(prompt)
```

`ChatService` calls `complete()`, not `stream_complete()`. The answer is fully generated before
anything is sent to the client. The route then replays it:

```python
_STREAM_CHUNK_CHARS = 40

async def _stream_answer(result: ChatAnswer) -> AsyncIterator[str]:
    for start in range(0, len(result.answer), _STREAM_CHUNK_CHARS):
        yield _sse_event("token", {"token": result.answer[start:start + _STREAM_CHUNK_CHARS]})
    yield _sse_event("citations", {"citations": [...], "session_id": result.session_id})
```

**Why not stream from the model?** Citations are derived from the finished answer — only after the
full text exists is it known which `[n]` markers were actually used. Streaming raw tokens would
mean either emitting citations before knowing which are real, or emitting inline `[3]` markers that
might never resolve to a source. Between "the text appears sooner" and "every citation shown is
one the answer actually used", the second was chosen.

The honest cost: **there is no first-token latency benefit.** The user waits for the entire
generation, then sees it replayed. On a slow local model that wait is noticeable. If genuine
streaming becomes a requirement, the shape of the fix is to stream tokens while buffering, then
emit the `citations` event at the end — the SSE contract already supports it, since `citations` is
a separate terminal event.

The frontend adds its own pacing (`hooks/use-chat-stream.ts`): 3 characters every 15 ms, then a
450 ms pause before the Sources panel appears. Without it the whole answer would arrive in one
burst over localhost. The Settings page exposes a speed multiplier
(`slow: 2 · normal: 1 · fast: 0.4 · instant: 0`).

## 7. The no-answer path

```python
if not chunks:
    answer = NO_ANSWER_RESPONSE
    citations = []
else:
    ...
```

`NO_ANSWER_RESPONSE = "I couldn't find that information in the uploaded documents."`

When retrieval returns nothing, **the model is never called.** There is nothing it could add: with
no context, the only correct answer is the fallback, and asking anyway would create hallucination
risk and cost latency for no benefit.

The same sentence is also what the system prompt instructs the model to produce when the retrieved
context does not answer the question — so the two paths converge on identical text. The frontend
matches it exactly (`NO_ANSWER_TEXT`) to render a muted, un-cited response style.

## 8. Citations

```python
_CITATION_MARKER_RE = re.compile(r"\[(\d+)\]")

def build_citations(results: list[SearchResult], answer: str) -> list[Citation]:
    cited_numbers = {int(m) for m in _CITATION_MARKER_RE.findall(answer)}
    return [Citation(number=number, document_id=result.document_id,
                     document_name=result.document_name, page=result.page, section=result.section)
            for number, result in enumerate(results, start=1) if number in cited_numbers]
```

The rule: **a citation appears only if the answer actually referenced it.**

Retrieving a chunk is not evidence the model used it. A chunk can clear the threshold and still be
unrelated; the model may correctly answer "I couldn't find that information" while five chunks sit
in the context. Listing them as Sources would falsely imply the answer was grounded in them.

The filter can only ever narrow: numbers come from the same positional enumeration
`PromptBuilder` used, so a citation can never point at a document that was not retrieved. A
hallucinated `[9]` when only 5 chunks were retrieved simply matches nothing and is dropped.

The frontend renders in-range `[n]` markers as clickable anchors into the Sources footer;
out-of-range markers are left as plain text.

## 9. Persistence and audit

Both turns are saved:

```python
await self._chat_history.save(ChatMessage(role=USER, content=question, citations=[], ...))
await self._chat_history.save(ChatMessage(role=ASSISTANT, content=answer, citations=citations, ...))
```

The user turn stores the **original** message. Citations are stored on the assistant message, so
reloading a conversation restores its Sources panels without re-running retrieval.

The audit entry captures the full turn:

```python
AuditEntry(
    action="chat.query", user_id=user_id, resource_id=session_id,
    query=message,                                   # what the user typed
    rewritten_query=rewritten_query,                 # what retrieval actually used
    retrieved_chunk_ids=[c.chunk_id for c in chunks],
    answer_snippet=answer[:200],
    detail=f"answer_length={len(answer)}",
    latency_ms=latency_ms,
)
```

Recording both query forms plus the retrieved chunk IDs is what makes a turn reconstructible after
the fact — the difference between "we log chat usage" and "we can prove what was surfaced to whom".

## 10. Client consumption

`streamChat()` (`frontend/services/chat-service.ts`) bypasses axios because `EventSource` cannot
send a POST body or an `Authorization` header. It uses `fetch`, reads `response.body`, splits on
`\n\n`, and dispatches `onToken` / `onCitations`.

`useChatStream` then manages the four display phases:

| Phase | UI |
| --- | --- |
| `waiting` | "Searching knowledge base…" with a typing indicator |
| `revealing` | Text appears progressively with a blinking cursor |
| `resolving` | "resolving citations…" for `RESOLVE_DELAY_MS` |
| `done` | Sources footer, timestamp, copy and regenerate actions |

"Stop" aborts the request if it is genuinely in flight and otherwise fast-forwards the reveal to
whatever is already buffered. "Regenerate" re-sends the previous user message as a new turn —
there is no backend regenerate endpoint.

## 11. Failure modes

| Failure | Result |
| --- | --- |
| Rewrite call fails | Silent fallback to the original message; turn proceeds |
| Retrieval finds nothing | Fixed no-answer sentence, no model call, no citations |
| Answer generation fails | `502` with the provider error class, as a normal JSON envelope |
| Embedding or vector store fails | `502` |
| Providers not configured | `503` |
| Message blank or > 8000 characters | `422` |
| Client aborts mid-stream | Server-side work is already complete; the turn is persisted and audited |

Because generation completes before the response starts, a provider failure produces a clean error
envelope rather than a truncated stream — the client never has to reason about a half-written
answer.
