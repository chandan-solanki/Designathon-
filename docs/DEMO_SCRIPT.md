# Demo Script

A 10-minute demonstration, minute by minute, plus the questions that get asked and how to answer
them.

> Want the whole thing written out to read aloud, with exact queries, their expected answers, and a
> printable cue card? See **[DEMO_SCRIPT_FULL.md](DEMO_SCRIPT_FULL.md)**. This document is the beat
> sheet and the larger question bank.

**The one thing to land:** most RAG demos show a chatbot answering from documents. This one shows
*two different users getting different answers to the same question, because of who they are* —
that is the enterprise problem, and it is the part that is hard to retrofit.

---

## Before you start

**Preparation (do this well in advance):**

```bash
./dev.sh
curl http://localhost:8000/api/v1/health     # must be providers_configured: true
```

Upload three documents as **Admin User**, with these tags:

| Document | ACL tags | Purpose |
| --- | --- | --- |
| `it_security_policy.pdf` | `AllEmployees` | Everyone can see it — the baseline |
| `remote_work_policy.docx` | `HR` | HR only — the trimming demonstration |
| A finance document | `Finance` | Finance only — reinforces the point |

Wait for all three to show `indexed`. **Run every query you plan to use at least once beforehand** —
partly to warm the model, partly so you know what the answers look like.

**Checklist:** two browser windows or profiles ready (Admin and Employee), Settings → Streaming
speed at `normal`, dark mode chosen deliberately, notifications silenced, and `docs/diagrams/` open
in a tab as backup if a live step fails.

**If you are on the local Ollama stack**, answers take 30–90 seconds. Say so once, up front, and use
the wait to narrate the architecture. Azure OpenAI is dramatically faster — if you have it
configured, demo on it.

---

## Minute 0:00–1:00 — The problem

> "Every organization has the same problem: policies, procedures and guidance spread across
> hundreds of documents. People can't find answers, so they ask a colleague, or they guess.
>
> The obvious fix is to point an LLM at it. That fails in two specific ways. First, the model
> makes things up — it will confidently invent a policy that doesn't exist. Second, and this is the
> one that stops enterprise deployments: a naive system indexes everything into one place, so any
> question can surface any document. Someone asks an innocent question and gets an answer sourced
> from a document they were never entitled to read.
>
> This system solves both. Every answer is grounded in real documents with citations you can click.
> And every user only ever sees answers from documents they're allowed to access — enforced in the
> retrieval layer, not as a filter afterwards."

## Minute 1:00–2:00 — Login and orientation

Show the login page.

> "Two ways in. Microsoft Entra ID is the production path — real corporate identity, real security
> groups. Developer Login is what I'll use today, because the tenant I built this against doesn't
> allow creating test users or custom groups, and demonstrating access control needs several users
> in different groups."

Sign in as **Admin User**. Walk the sidebar briefly — Chat, Documents, Search, Dashboard, Audit log.

> "Note that Dashboard, Documents and Audit log only appear for administrators."

## Minute 2:00–3:30 — A grounded, cited answer

Go to **Chat**. Ask:

> **"What are the password requirements?"**

While it runs:

> "Behind this: the question is embedded into a vector, searched against indexed document chunks
> filtered by my group membership, and the top results are assembled into a prompt that instructs
> the model to answer *only* from those excerpts and cite every claim."

When the answer arrives, **click a citation marker**.

> "Every claim is cited. This jumps to the source — document, page, section. You can verify the
> answer rather than trusting it."

Then ask something not in the corpus:

> **"What is the company's parental leave policy?"**

> "It says it couldn't find that information. It doesn't guess. When retrieval finds nothing
> relevant, the language model isn't called at all — there's nothing for it to ground an answer in,
> so the only correct response is to say so."

*This is a strong moment. Do not rush it — an LLM that declines to answer is more impressive to a
risk-aware audience than one that always answers.*

## Minute 3:30–5:00 — Security trimming *(the centerpiece)*

> "Now the part that matters."

Ask, still as Admin:

> **"What is the remote work policy?"**

Get a full answer, citing the HR-tagged document.

Switch to the second window. Sign in as **Employee User**. Ask the **identical question**.

> "Same question, same system, same knowledge base. Different answer — because this user isn't in
> the HR group, and that document is tagged HR."

> "Two things worth noticing. First, they don't get an 'access denied' — they get 'I couldn't find
> that information', exactly as if the document didn't exist. Telling them a restricted document
> matched would itself leak something.
>
> Second, this isn't a filter applied to the results. The access check happens *inside* the vector
> search, before ranking. The restricted content is never retrieved, never scored, and never enters
> the prompt. There's no code path in this system that can search without a user's group
> membership — it's a required argument, not an optional one."

*If you demo only one thing, demo this.*

## Minute 5:00–6:00 — Follow-up questions

Back as **Admin User**, in the same conversation:

> **"What about managers?"**

> "That question is meaningless on its own — 'what about managers' retrieves nothing useful. The
> system rewrites it against the conversation into a standalone query: 'What does the remote work
> policy say about managers?' — and uses that for retrieval only. What you see, and what gets
> stored, is what I actually typed."

## Minute 6:00–7:00 — Document management

Go to **Documents**.

> "Administrators manage the knowledge base here. Upload takes a PDF or Word document, and requires
> at least one access tag — that's what controls who can retrieve it. There's no default, because
> either default would be wrong."

Open the upload dialog and show the tag selection, then close it. Point at the status column.

> "Documents move through parsing, chunking, embedding, indexing. Failures are visible with a
> reason, and can be reindexed once fixed. The most common failure is a scanned document with no
> text layer — which is exactly what Azure Document Intelligence solves, and that's a configuration
> switch, not a rewrite."

## Minute 7:00–8:00 — Search Explorer and the audit log

Go to **Search**, query "password".

> "This is retrieval with no generation — the raw excerpts with relevance scores. Useful for
> verifying what the knowledge base actually contains, and for tuning."

Go to **Audit log**.

> "Every search and every chat turn is recorded: who, what they asked, what the query was rewritten
> to, which specific chunks were retrieved, and how long it took.
>
> That last part is what makes this auditable rather than just logged. You can reconstruct exactly
> what was surfaced to which person — which is what you need to *prove* access control worked, not
> just assert it."

## Minute 8:00–9:00 — The architecture

Show `docs/diagrams/architecture.png`, or the sidebar Dashboard while you talk.

> "One design decision explains most of this. The business logic depends on nine interfaces —
> storage, parsing, embedding, vector search, generation, identity, and three repositories. There
> are two complete sets of implementations: one local, one Azure.
>
> Right now this is running fully offline — Ollama, Chroma, SQLite, a mock identity provider. No
> cloud account. Switching to Azure OpenAI, Azure AI Search, Cosmos DB, Blob Storage, Document
> Intelligence and Entra ID is seven environment variables. No code changes.
>
> That's not architecture for its own sake. It meant every feature could be built and tested
> offline with no quota and no cost, and it means the cloud stack can be adopted one capability at
> a time."

Optionally show `docs/diagrams/provider-abstraction.png`.

## Minute 9:00–10:00 — Close

> "To summarize: grounded answers with clickable citations; a system that says 'I don't know'
> rather than inventing; access control enforced inside retrieval, not bolted on; a full audit
> trail; and infrastructure that's swappable by configuration.
>
> It's not finished. The retrieval path is fully access-controlled, but the document management and
> audit endpoints are currently authenticated-only — they check that you're signed in, not which
> group you're in. That's the next sprint, and it's documented rather than hidden. There's also no
> deployment automation yet.
>
> Happy to go deeper on any part."

*Ending on a real limitation builds far more credibility than claiming completeness. Every
technical audience assumes there are gaps; naming them means they trust the rest.*

---

## Anticipated questions

**"Does it hallucinate?"**
> The system prompt restricts it to the retrieved excerpts, and when retrieval finds nothing the
> model isn't called at all — you get a fixed response. Citations are derived from the finished
> answer: only markers the model actually used become sources, so a source list can't imply
> grounding that isn't there. It can still summarize retrieved content imperfectly, which is why
> every claim is clickable back to the source.

**"How does the access control actually work?"**
> Every document carries access tags at upload. Those tags are copied onto every chunk, so they
> live inside the vector store. At query time the user's groups come from their validated token and
> become a filter applied *before* the nearest-neighbour search. Unauthorized chunks are never
> candidates. And the retrieval function requires the groups argument — there's no overload that
> omits it, so it can't be skipped by accident.

**"Why not post-filter the results?"**
> Two reasons. It silently degrades quality: ask for five results, discard four as unauthorized,
> return one. And it leaks — result counts, scores and timing would all vary with content the user
> can't see.

**"Why Azure AI Search rather than a dedicated vector database?"**
> Native security filtering applied pre-ranking, which is the exact primitive this problem needs;
> it's a managed service with hybrid search and semantic ranking available; and it sits in the same
> tenancy and identity model as everything else. That said, the vector store is behind an
> interface — swapping it is one adapter class.

**"Why not LangChain or LlamaIndex?"**
> The pipeline here is genuinely simple: embed, search with a filter, build a prompt, call a model,
> parse citations. Those are a few hundred lines of explicit code. A framework would add a
> dependency, an abstraction layer and a debugging surface without removing any of the work that
> actually matters — which was the security filtering and the citation correctness, neither of
> which a framework gives you.

**"Why is there a mock login?"**
> The tenant available for this project doesn't allow creating internal users or assigning custom
> security groups. Demonstrating access control requires several users in different groups, so the
> mock provider seeds four personas. The Entra implementation is complete and validated by tests —
> it's a configuration switch. It's an environmental constraint, not a shortcut.

**"Is it actually streaming?"**
> Not from the model, and that's deliberate. The answer is generated fully, then replayed over
> Server-Sent Events. Citations are derived from the completed answer — streaming raw tokens would
> mean showing citation markers before knowing which ones resolve to a real source. We chose
> citation correctness over time-to-first-token. The SSE contract already supports switching if
> that trade changes.

**"How does it handle scanned documents?"**
> With the local parser, they fail cleanly with 'No extractable text found' — visible in the UI and
> reindexable. Switching the parser to Azure Document Intelligence adds OCR, and that's one
> environment variable.

**"What does this cost to run?"**
> Azure OpenAI per token is the recurring cost — note a follow-up question costs two model calls,
> one to rewrite the query and one to answer. AI Search is a fixed tier cost. Cosmos and Blob are
> minor at this scale, though the audit log grows without bound and needs a retention policy.
> Retrieval depth is a direct lever: five chunks per answer by default.

**"How large a corpus does it handle?"**
> The retrieval side scales with the vector store — Azure AI Search handles far more than we're
> testing. The current limit is ingestion: it runs synchronously inside the request, so a very
> large document can approach a gateway timeout. Moving that behind a queue is a known next step,
> and the status model already supports it.

**"What's the test coverage?"**
> 382 backend tests, 53 frontend unit tests, 24 browser tests. That includes an end-to-end test
> asserting different personas get different results for the same query, and an architecture test
> that fails if domain code ever imports a cloud SDK. There's no coverage percentage — no coverage
> tooling is configured.

**"Is it production ready?"**
> The retrieval path is. Two things block a real deployment, both documented: the admin and
> document endpoints authenticate but don't check group membership, and there's no deployment
> automation — no Dockerfile, no infrastructure-as-code, no CI. The first is roughly a sprint.

**"What would you do differently?"**
> Enforce authorization at the endpoint layer from the start rather than only at retrieval — the
> exception type and the 403 mapping exist and are unused, which shows it was anticipated and
> deferred, and deferring it was the wrong call. I'd also fix the settings-loading defect that makes
> ten tests fail on a configured machine, because a test suite that's red for a known reason
> trains people to ignore it.

---

## If something goes wrong

| Problem | Recovery |
| --- | --- |
| Answer is slow | Say so once and narrate the architecture while it runs. Do not fill silence with apologies. |
| "Couldn't find that information" unexpectedly | Open Search Explorer and run the same phrase — it shows raw retrieval and diagnoses it live, which is itself a good demonstration. |
| A service is down | `curl /api/v1/health` on screen — it names the exact misconfiguration. That failure mode is a feature; show it as one. |
| Upload fails | Use an already-indexed document; the pipeline was shown at preparation time. |
| Everything is broken | Fall back to `docs/diagrams/` and walk the architecture. The design decisions are the substance. |

---

## Shorter versions

**Five minutes:** problem (1:00) → grounded cited answer (1:30) → security trimming with two users
(2:00) → architecture switch (0:30). Drop follow-ups, documents, search and audit.

**Two minutes:** ask a question, click a citation, then show the same question as a second user
getting a different answer. That single contrast is the whole product.
