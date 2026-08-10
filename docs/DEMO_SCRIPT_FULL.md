# Full Demo Script — Word for Word

Everything you say and everything you click, start to finish. Read it aloud twice before the demo,
then run the demo from the **[Cue card](#cue-card)** at the bottom.

[DEMO_SCRIPT.md](DEMO_SCRIPT.md) is the companion: the same demo as a beat sheet, plus a much
larger anticipated-question bank. This document is the *spoken* version.

- **Runtime:** 10 minutes of speaking, plus model latency (see [Timing reality](#timing-reality)).
- **Bracketed lines** `[LIKE THIS]` are stage directions — do them, don't read them.
- **Everything else is spoken verbatim.** It's written to be said out loud, not read off a slide.

**The single thing to land:** most RAG demos show a chatbot answering from documents. This one
shows **two people asking the identical question and getting different answers because of who they
are**. That is the enterprise problem, and it is the part that cannot be retrofitted.

---

## Setup

### 1. Start the stack

```bash
./dev.sh
curl http://localhost:8000/api/v1/health
```

Confirm the response contains `"providers_configured": true`. If it doesn't, the JSON names the
exact missing variable — fix it before continuing.

### 2. Load the corpus

Sign in as **Admin User** at <http://localhost:3000>, go to **Documents**, and upload:

| # | File (in `sample_docs/`) | Access tags | Role in the demo |
| --- | --- | --- | --- |
| 1 | `it_security_policy.pdf` | `AllEmployees` | The baseline — everyone can retrieve it |
| 2 | `remote_work_policy.docx` | `HR` | **The centerpiece** — only HR can retrieve it |
| 3 | `onboarding_checklist_scanned.pdf` | `AllEmployees` | *Optional.* Scanned, no text layer — it will **fail**, on purpose |

Wait until documents 1 and 2 both read `indexed`. Document 3 will land on `failed` with
*"No extractable text found"* — that is the intended outcome and a genuinely good beat, but skip it
if you're tight on time.

There is no Finance document in `sample_docs/`. Two documents are enough — the contrast between
`AllEmployees` and `HR` is the whole demonstration.

### 3. Rehearse every query

Run all six queries from this script at least once before you present. This warms the model and,
more importantly, means you already know what the answers look like when you're standing in front
of people.

### 4. Final checks

- Two browser windows side by side — **Window A** signed in as Admin, **Window B** on the login page
- Zoom to ~125% so text is readable on a projector
- **Settings → Streaming speed → Normal**
- Light or dark mode chosen deliberately — don't switch mid-demo
- Notifications silenced, `docs/diagrams/architecture.png` open in a spare tab as a fallback
- The `/health` endpoint open in another spare tab

### Timing reality

On the default local stack (Ollama `qwen2.5:3b`) an answer takes **30–90 seconds**. Say so once, at
the top, and then use the wait to narrate architecture — the script below gives you something real
to say during every wait. If you have Azure OpenAI configured, demo on that instead; it's several
times faster.

---

## 0:00 – 1:00 · The problem

> Every organization has the same problem. The answer to "how many days notice do I need", or "what
> counts as a security incident", exists — it's written down, in a policy document, somewhere. But
> nobody can find it. So people ask a colleague, or they guess.
>
> The obvious fix is to point a language model at all of it. That fails in two specific ways.
>
> The first one everybody already knows: the model makes things up. Ask it about a policy that
> doesn't exist and it will confidently invent one, in the right tone, with the right formatting.
>
> The second one is the one that actually stops enterprise deployments, and it gets much less
> attention. A naive system indexes everything into one place. Once it's in there, any question can
> surface any document. Someone asks a perfectly innocent question and gets back an answer sourced
> from a salary review, or an HR investigation, or a board memo — something they were never entitled
> to read. And they never asked for it. The system volunteered it.
>
> This project solves both. Every answer is grounded in real documents, with citations you can
> click and verify. And every user only ever sees answers built from documents they're allowed to
> access — enforced inside the retrieval layer, not filtered out afterwards.
>
> Let me show you.

`[SHARE SCREEN — Window A, login page]`

---

## 1:00 – 2:00 · Login and orientation

`[POINT AT THE TWO SIGN-IN OPTIONS]`

> Two ways in. Microsoft Entra ID is the production path — real corporate identity, real Entra
> security groups, and those groups flow straight into access control.
>
> I'll use Developer Login today, and I want to be upfront about why. The tenant I built this
> against doesn't permit creating internal test users or custom security groups, and demonstrating
> access control needs several users in different groups. So there's a mock identity provider that
> seeds four personas. The Entra implementation is complete and covered by tests — it's the same
> interface, chosen by one environment variable.

`[CLICK "Admin User" → land on Chat]`

`[RUN A FINGER DOWN THE SIDEBAR]`

> Chat, Search, Documents, Dashboard, Audit log.
>
> Two of these are worth flagging now. Search is retrieval with no generation — the raw evidence,
> which I'll come back to. And Dashboard, Documents and Audit log only appear because I'm signed in
> as an administrator; a regular employee sees Chat and Search and nothing else.

---

## 2:00 – 3:30 · A grounded, cited answer

`[GO TO CHAT. TYPE, DON'T PASTE — it reads as real]`

> **What are the password requirements?**

`[PRESS ENTER. WHILE IT RUNS:]`

> While that's working, here's what's actually happening.
>
> My question gets turned into a vector — a numeric representation of its meaning. That vector is
> searched against every indexed chunk of every document, but the search is constrained to the
> groups on my token before it ranks anything. The top five surviving chunks get assembled into a
> prompt with an instruction that is very blunt: answer **only** from these excerpts, cite every
> claim, and if the answer isn't in them, say so.
>
> The model never sees the corpus. It only ever sees five excerpts and a question.

`[WHEN THE ANSWER ARRIVES — read one line of it aloud so they know it's real]`

> There it is — twelve characters minimum, mixed character types, ninety-day rotation, no reuse
> across the last ten, and multi-factor mandatory for anything touching customer or financial data.
>
> And every one of those claims is numbered.

`[CLICK CITATION [1] — the Sources footer expands / scrolls]`

> That's the source. Document, section, and the actual excerpt the claim came from. You're not
> asked to trust the model — you can go and check it in about four seconds.
>
> One detail that matters more than it looks: those citations are derived from the *finished*
> answer. Only markers the model actually used become entries in the source list. So the sources
> can never imply grounding that isn't there.

`[NEW MESSAGE — same conversation is fine]`

> **What is the company's parental leave policy?**

`[WAIT FOR THE RESPONSE — it will be the fixed no-answer sentence]`

> "I couldn't find that information in the uploaded documents."
>
> There is no parental leave policy in this knowledge base, and it says so. It doesn't reach for
> general knowledge, it doesn't produce a plausible-sounding paragraph about statutory minimums.
>
> And it's stronger than a prompt instruction. When retrieval comes back with nothing above the
> relevance threshold, **the language model is never called at all**. There is nothing for it to
> ground an answer in, so the only correct response is the one you're looking at. That's a code
> path, not a request to behave.

`[PAUSE HERE. Let it sit for two seconds. A system that declines to answer is more impressive to a
risk-aware audience than one that always answers — don't step on it.]`

---

## 3:30 – 5:30 · Security trimming — the centerpiece

> Right. This next part is the one I actually built this project for.

`[STILL WINDOW A, ADMIN]`

> **What is the remote work policy?**

`[WAIT. WHILE IT RUNS:]`

> I'm signed in as an administrator, and this account is in the HR group. The remote work policy
> document is tagged HR.

`[ANSWER ARRIVES — full answer citing the HR document]`

> Full answer. Ninety-day probation before you're eligible, manager approval renewed annually, core
> hours of ten to three, fifty dollars a month toward home internet. Cited back to the remote work
> policy.

`[SWITCH TO WINDOW B. SIGN IN AS "Employee User". GO TO CHAT.]`

> Now — same system, same knowledge base, same server, same index. Different person. This account
> is only in AllEmployees.
>
> And I'm going to ask the identical question.

`[TYPE THE EXACT SAME QUESTION — say it aloud as you type so they see it's identical]`

> **What is the remote work policy?**

`[WAIT FOR THE NO-ANSWER RESPONSE]`

> "I couldn't find that information in the uploaded documents."
>
> Two things worth noticing here, and the second one is the important one.
>
> First — she doesn't get "access denied". She gets exactly the same response she'd get if the
> document had never been uploaded. That's deliberate. Telling somebody that a restricted document
> matched their query is itself a disclosure; you've just confirmed that a remote work policy
> exists and that it's sensitive enough to hide. So the system is indistinguishable from one where
> the document isn't there.
>
> Second, and this is the architectural point: **this is not a filter on the results**. The system
> did not retrieve the remote work policy and then remove it. The group check happens *inside* the
> vector search, before ranking. The restricted chunks were never candidates — never fetched, never
> scored, never in the prompt.
>
> And it can't be skipped by accident, because the retrieval function takes the caller's groups as
> a **required argument**. There is no overload that omits it. There is no code path in this system
> that can search without a user context. That's not a policy we follow — it's a signature that
> won't compile otherwise.

`[If you demo only one thing today, this was it. Move on cleanly — don't over-explain it.]`

---

## 5:30 – 6:30 · Follow-up questions

`[BACK TO WINDOW A — ADMIN — SAME CONVERSATION as the remote work question]`

> **Who approves it?**

`[WAIT. WHILE IT RUNS:]`

> That question is meaningless on its own. "Who approves it" — approves what? Embed that and you
> retrieve noise.
>
> So before retrieval, the system takes the conversation history and rewrites the question into a
> standalone one. Roughly: "Who approves a remote work arrangement?" That rewritten version is used
> **for retrieval only**. What you see on screen, and what's stored in the conversation, is what I
> actually typed.

`[ANSWER: the employee's direct manager, renewed annually]`

> The employee's direct manager, renewed annually. Correct, cited, and I never had to repeat myself.
>
> The rewrite is best-effort, by the way — if that call fails for any reason, it falls back to the
> raw question rather than failing the turn.

---

## 6:30 – 7:30 · Managing the knowledge base

`[GO TO DOCUMENTS]`

> This is where administrators manage the corpus.

`[OPEN THE UPLOAD DIALOG. POINT AT THE TAG SELECTOR. DON'T UPLOAD.]`

> Upload takes a PDF or a Word document, and it requires at least one access tag. There's no
> default, and that's a deliberate refusal — a default of "everyone" leaks by accident, and a
> default of "nobody" makes the document invisible and gets ignored. Somebody has to decide.
>
> Those tags get copied onto every chunk at index time. That's what makes the filtering you just
> saw possible at query time.

`[CLOSE THE DIALOG. POINT AT THE STATUS COLUMN.]`

> Documents move through parsing, chunking, embedding, and indexing, and you can see which stage
> each one is at.

`[If you loaded the scanned document, point at its failed row:]`

> That one failed, and it tells you why: no extractable text found. It's a scanned document — an
> image of a page with no text layer underneath. The local parser can't read it, so rather than
> indexing an empty document and quietly returning nothing forever, it fails loudly and stays
> reindexable.
>
> That specific failure is exactly what Azure Document Intelligence solves — it does OCR and layout
> extraction. Switching the parser to it is one environment variable, and then this document
> reindexes and works. Which is a good bridge to the architecture.

---

## 7:30 – 8:30 · Evidence: Search Explorer and the audit log

`[GO TO SEARCH. QUERY: password]`

> This is retrieval with no generation at all — the raw chunks, with relevance scores, exactly as
> they'd be handed to the model. It's what I use to answer "why did it say that?", and it's how you
> tune the corpus. It runs through the same access-controlled path, so what you see here is what
> *this user* can reach.

`[GO TO AUDIT LOG]`

> And every search and every chat turn is recorded. Who asked, what they asked, what the query was
> rewritten to, **which specific chunks came back**, a snippet of the answer, and how long it took.
>
> That chunk-level detail is what makes this auditable rather than merely logged. If somebody asks
> six months from now what this system disclosed to a particular person on a particular day, you
> can reconstruct it exactly. You can *prove* the access control worked, rather than asserting it.
>
> For a regulated organization, that's usually the difference between a pilot and a deployment.

---

## 8:30 – 9:30 · The architecture

`[SWITCH TO THE architecture.png TAB, or just keep talking over the Dashboard]`

> One design decision explains most of what you've seen.
>
> The business logic doesn't depend on any cloud SDK. It depends on nine interfaces — storage,
> document parsing, embedding, vector search, generation, identity, and three repositories for
> metadata, chat history and the audit log. There's a test that fails the build if anything in the
> domain layer ever imports a vendor SDK directly.
>
> There are two complete sets of implementations behind those interfaces.
>
> What you've been watching runs **fully offline**. Ollama for embedding and generation, Chroma as
> the vector store, SQLite for metadata, local disk for files, the mock identity provider. No cloud
> account, no API key, no network.
>
> The other set is Azure: Azure OpenAI, Azure AI Search, Cosmos DB, Blob Storage, Document
> Intelligence, and Entra ID. Switching is environment variables. Not a branch, not a rewrite —
> configuration, read once at startup.
>
> And it's per-capability. You can move retrieval to Azure AI Search while generation stays local,
> or adopt Entra ID on its own.
>
> That wasn't architecture for its own sake. It meant every single feature was built and tested
> offline with no quota, no cost and no latency — which on a deadline is the difference between
> shipping and not. And it means the cloud path can be adopted one service at a time instead of as
> one irreversible commitment.

---

## 9:30 – 10:00 · Close

> So, to pull it together.
>
> Grounded answers with clickable citations. A system that says "I don't know" instead of inventing,
> and doesn't even call the model when it has nothing to ground on. Access control enforced inside
> retrieval rather than bolted on afterwards, on a code path that can't be bypassed. A full audit
> trail down to the individual chunk. And an infrastructure story that's swappable by configuration.
>
> It is not finished, and I'd rather tell you where than have you find it.
>
> The retrieval path is fully access-controlled — that's the part I've been showing you, and it's
> solid. But the document management and audit endpoints are currently authenticated-only. They
> check that you're signed in, not which group you're in. So an authenticated user could call those
> APIs directly and see more than the UI shows them. That's the next sprint, the exception type and
> the 403 mapping are already in the code waiting to be raised, and it's written up in the security
> documentation rather than hidden.
>
> There's also no deployment automation yet — no Dockerfile, no infrastructure-as-code, no CI.
>
> Everything else you've seen works, today, on this machine, with no cloud account. Happy to go as
> deep as you want on any part of it.

`[STOP TALKING. Ending on a real limitation buys more credibility than claiming completeness — every
technical judge assumes there are gaps, and naming them yourself means they trust everything else.]`

---

## Exact queries and what comes back

Memorize this table. It's the difference between reacting to your own demo and running it.

| # | Query | As | Expected |
| --- | --- | --- | --- |
| 1 | What are the password requirements? | Admin | 12+ chars, mixed types, 90-day rotation, no reuse across last 10, MFA for customer/financial data — cited to IT Security Policy §3 |
| 2 | What is the company's parental leave policy? | Admin | *"I couldn't find that information in the uploaded documents."* |
| 3 | What is the remote work policy? | Admin | Full answer — 90-day probation, manager approval renewed annually, core hours 10–3, $50/mo internet |
| 4 | What is the remote work policy? | **Employee** | *"I couldn't find that information in the uploaded documents."* ← **the centerpiece** |
| 5 | Who approves it? | Admin, same thread | Direct manager, renewed annually — demonstrates query rewriting |
| 6 | `password` (Search Explorer) | Admin | Raw chunks with relevance scores, no generation |

**Backup queries if one underperforms** — all answerable from the IT Security Policy, which every
persona can see:

- *"How quickly do I have to report a security incident?"* → within one hour; failing to report
  within twenty-four hours is itself a violation
- *"What are the data classification tiers?"* → Public, Internal, Confidential, Restricted
- *"Can I use public Wi-Fi?"* → HR-tagged; only with the corporate VPN — **also works as an
  alternative centerpiece contrast**

---

## The six questions judges actually ask

Verbatim answers. The full bank is in [DEMO_SCRIPT.md](DEMO_SCRIPT.md#anticipated-questions).

**"Does it hallucinate?"**

> The system prompt restricts it to the retrieved excerpts, and when retrieval finds nothing above
> the threshold the model isn't called at all — you get a fixed sentence. Citations are derived from
> the completed answer, so the source list can't imply grounding that isn't there. It can still
> summarize a retrieved passage imperfectly, which is exactly why every claim is one click from its
> source.

**"How does the access control actually work?"**

> Every document gets access tags at upload. Those tags are copied onto every chunk, so they live
> inside the vector store next to the embeddings. At query time the user's groups come out of their
> validated token and become a filter applied before the nearest-neighbour search. Unauthorized
> chunks are never candidates. And the retrieval function requires the groups argument — there's no
> version of it that omits them.

**"Why not just filter the results afterwards?"**

> Two reasons. It silently degrades quality — you ask for five results, four are unauthorized, the
> user gets one and has no idea why the answer is thin. And it leaks: result counts, scores and
> response timing all vary with content the user can't see, which is a side channel.

**"Why not LangChain or LlamaIndex?"**

> The pipeline here is genuinely small — embed, search with a filter, build a prompt, call a model,
> parse citations. A few hundred lines of explicit code. A framework would add a dependency, an
> abstraction layer and a debugging surface without removing the two things that were actually hard:
> the security filtering and the citation correctness. Neither of those comes out of the box.

**"Is it really streaming?"**

> Not from the model, and that's a deliberate trade. The answer is generated fully, then replayed
> over Server-Sent Events. Citations are derived from the completed answer — streaming raw tokens
> would mean rendering citation markers before knowing whether they resolve to a real source. I
> chose citation correctness over time-to-first-token. The SSE contract already supports switching
> if that trade ever changes.

**"Is it production ready?"**

> The retrieval path is. Two things block a real deployment and both are documented. The admin and
> document endpoints authenticate but don't check group membership — so the UI restriction isn't
> enforced at the API. And there's no deployment automation: no Dockerfile, no infrastructure-as-
> code, no CI. The first is about a sprint's work and the exception type is already in place.

---

## If something goes wrong

| Problem | What you say and do |
| --- | --- |
| The answer is slow | Say it once — *"local model, thirty seconds, let me use the time"* — then narrate architecture. Never fill the silence with apologies. |
| Unexpected "couldn't find that information" | *"Let me show you how I'd debug that."* Open Search Explorer, run the same phrase. Diagnosing it live is itself a good demo. |
| A service is down | Open the `/health` tab on screen. It names the exact misconfiguration. *"That failure mode is a feature — it starts, tells you what's wrong, and returns 503 instead of crash-looping."* |
| An upload fails | Use an already-indexed document. You showed the pipeline during setup. |
| The frontend hangs | Reload. Auth is in `localStorage`, so you stay signed in. |
| Everything is broken | Go to `docs/diagrams/` and walk the architecture. The design decisions are the substance; the UI is the evidence. |

---

## Shorter cuts

**Five minutes** — problem (1:00) → grounded cited answer (1:30) → the two-user contrast (2:00) →
architecture switch (0:30). Drop follow-ups, documents, search and audit.

**Two minutes** — ask a question, click a citation, then ask the same question as a second user and
get nothing. That single contrast is the entire product.

**Sixty seconds, no laptop** —

> It's a RAG assistant over company documents, with two things most of them don't have. It refuses
> to answer when it hasn't retrieved anything, instead of inventing something. And access control
> runs inside the vector search, so two people asking the identical question get different answers
> based on their security groups — and the one without access can't tell the difference between
> restricted and non-existent. It runs fully offline on a laptop, or fully on Azure, and switching
> is environment variables.

---

## Cue card

Print this. Everything above is preparation; this is what you glance at while presenting.

```
0:00  PROBLEM        hallucination + everything-in-one-index leaks
1:00  LOGIN          Entra is prod / dev login because tenant can't make test groups
2:00  Q1 passwords   → click citation [1]
      Q2 parental    → "couldn't find" — model NEVER CALLED.  ** PAUSE **
3:30  Q3 remote work  as ADMIN     → full answer
      Q3 remote work  as EMPLOYEE  → nothing        ** THE MOMENT **
      not a filter · inside the search · required argument
5:30  Q4 "who approves it?"  → rewriting, retrieval only
6:30  DOCUMENTS      tags required, no default · scanned doc fails loudly
7:30  SEARCH         raw evidence    AUDIT  which chunks, per user
8:30  ARCHITECTURE   9 interfaces · 2 impl sets · offline now · Azure = env vars
9:30  CLOSE          name the gap: endpoints authn-only, no deploy automation
```
