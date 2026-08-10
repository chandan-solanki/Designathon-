# User Guide

Every screen, what it does, and what it will not do.

---

## Signing in

Open the application and you land on the login page.

**Sign in with Microsoft** — the production method. Opens a Microsoft popup; sign in with your work
account. Your access is determined by the security groups your account belongs to.

**Developer Login** — select a demo persona from the dropdown and press Continue. Available when
the deployment enables it, and intended for local development and demonstrations.

| Persona | Access groups |
| --- | --- |
| Admin User | Admin, Finance, HR, AllEmployees |
| HR User | HR, AllEmployees |
| Finance User | Finance, AllEmployees |
| Employee User | AllEmployees |

If the Microsoft button is greyed out, that deployment has not been configured for Microsoft
sign-in; the text under the button says so.

Sessions expire after a period of inactivity and you will be returned to the login page. Microsoft
sessions renew silently in the background; developer sessions do not, and end after 8 hours.

## What you can see

**You only ever see answers drawn from documents your groups can access.** Every document is
tagged with the groups permitted to read it, and every search and question is filtered by your own
group membership before anything is retrieved.

If content exists but is not tagged for your groups, the system behaves as though it does not exist
— you get no results and no "access denied" message. That is deliberate: telling you a restricted
document matched your query would itself reveal something about it.

Three screens are restricted to administrators: **Dashboard**, **Documents** and **Audit log**. If
you are not in the `Admin` group they do not appear in the sidebar.

## Chat

The main screen. Ask a question in plain language and get an answer built from the organization's
documents.

**Asking.** Type in the box at the bottom and press Enter (Shift+Enter for a new line). A new
conversation shows four suggested questions to start from.

**Reading the answer.** The answer appears progressively. You will see:

1. "Searching knowledge base…" while retrieval runs.
2. The answer appearing, with a blinking cursor.
3. "resolving citations…" briefly.
4. The finished answer with a **Sources** panel.

**Citations.** Numbered markers like `[1]` appear inline. Click one to jump to that source in the
Sources panel; sources are grouped by document and show the page and section. Administrators get an
"Open" link to the document's details.

**If the answer is "I couldn't find that information in the uploaded documents."** — the system
found nothing relevant that you have access to. It will not guess. Try different wording, or check
with an administrator that the document exists and is tagged for your groups.

**Follow-up questions work.** Ask "What is the remote work policy?" then "What about managers?" —
the system resolves the reference against the conversation.

**Actions on an answer** (hover over it): copy the text, and on the most recent answer, regenerate
it.

**Stop** interrupts a response in progress and keeps whatever has arrived.

### Conversations

Past conversations appear under **Recent** in the sidebar, newest first. With more than six, a
search box and a sort control (Recent / Name) appear.

The **⋯** menu on a conversation offers: Rename, Pin (keeps it at the top), Duplicate (a local
copy), Export (Markdown, PDF or JSON) and Delete.

> **Rename, pin, duplicate and delete only affect this browser.** They are saved locally, not on
> the server. Deleting removes the conversation from your list on this device; the conversation
> itself, and its audit record, remain on the server. You will not see these changes on another
> device.

Exporting to PDF opens your browser's print dialog — choose "Save as PDF".

## Search

**Search Explorer** shows raw retrieval with no generated answer: the actual excerpts the system
would use to answer, with relevance scores.

Useful when you want to read the source material directly rather than a summary, or to check
whether the knowledge base contains something at all.

**Running a search.** Type a query, optionally change the number of results (3, 5, 10 or 20), and
press Search.

**Results** show the filename, a relevance score, the section heading and page, and the matching
text with your search terms highlighted. Long excerpts collapse with "Show more". Each result has a
copy button.

**Narrowing results.** Once you have results you can filter by document or page and re-sort by
similarity, filename or page. These narrow what has already been returned rather than running a new
search.

**Recent and saved searches** appear below the box before you search. Save one with the star icon.
These are stored in your browser only.

An empty result means either nothing relevant exists, or nothing relevant exists *that you can
access* — the two are indistinguishable by design.

## Documents *(administrators)*

Manage the knowledge base.

**Uploading.**

1. Press **Upload**.
2. Drag a file onto the drop zone, or click to browse. PDF and Word documents are supported.
3. **Select at least one ACL tag.** This is required — it decides who can retrieve the document's
   content. A document tagged `HR` is only ever surfaced to people in the HR group.
4. Press Upload.

A progress bar shows the transfer, then processing continues: **uploaded → parsing → chunking →
embedding → indexed**. This happens while you wait — a large document can take a while. You are
notified when it finishes.

**Status meanings.**

| Status | Meaning |
| --- | --- |
| `indexed` | Ready. Answerable in chat and search. |
| `parsing` / `chunking` / `embedding` | In progress |
| `failed` | Something went wrong. Open the row to read the reason. |

The most common failure is **"No extractable text found in document"** — a scanned document with no
text layer. Ask an administrator to enable Document Intelligence processing, then reindex it.

**The table** supports search by filename, sorting by filename/status/date, and pagination. Select
several rows with the checkboxes for bulk reindex or delete.

**Per-document actions** (the ⋯ menu):

- **View metadata** — full details, including ACL tags, uploader and any error, plus a search within
  that document.
- **Reindex** — reprocesses the stored file. Use after fixing a failure or changing processing
  settings. The document is briefly unavailable.
- **Delete** — permanently removes the file, its metadata and its indexed content. This cannot be
  undone.

> **File sizes are only shown for documents uploaded from this browser.** The system does not store
> file sizes centrally, so documents uploaded elsewhere show "—".

## Dashboard *(administrators)*

An overview of the knowledge base.

- **Four counters** — documents uploaded, documents indexed, chat sessions, audit entries.
- **Activity, last 14 days** — chat sessions and document uploads over time.
- **Search & chat volume, last 14 days** — query volume by type.
- **Top queries** — the most frequently asked questions, which is a good signal for what to document
  next.
- **Most active users**.
- **Storage usage** — see the file-size caveat above; the card states how many documents it has
  size data for.
- **Quick actions** — new chat, upload a document, run a search.
- **Recent sessions / documents / activity** — the five most recent of each.

## Audit log *(administrators)*

Every recorded action, newest first: timestamp, user, action, query, number of chunks retrieved and
latency.

Actions recorded: `chat.query`, `search.query`, `document.upload`, `document.delete`,
`document.reindex`.

Filter by user with the dropdown. Scroll to load more, or use the "Load more" button.

Because the log records which excerpts were retrieved for each query, it can answer "what was this
person actually shown?" — which is what makes it useful for reviewing access.

## Settings

Preferences for the interface. **All are saved to this browser only** — they do not follow you to
another device.

- **Theme** — System, Light or Dark.
- **Font size** — Small, Medium or Large.
- **Compact mode** — tighter spacing.
- **Chat width** — Narrow, Default or Wide.
- **Streaming speed** — how quickly answers appear. `Instant` shows the whole answer at once. This
  affects display only, not how fast the answer is produced.
- **Keyboard shortcuts** — the reference list.

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl`/`Cmd` + `K` | Command palette — jump to any page or conversation |
| `Ctrl`/`Cmd` + `/` | Go to chat and focus the message box |
| `Enter` | Send message |
| `Shift` + `Enter` | New line |
| `Escape` | Close a dialog or the palette |
| `↑` / `↓` then `Enter` | Navigate the command palette |

## On mobile

The sidebar becomes a drawer behind the menu button in the top bar. Everything else is available;
tables scroll horizontally.

## Common questions

**Why does it say it can't find something I know exists?** Either the document has not been
uploaded and indexed, or it is not tagged for your groups. Ask an administrator.

**Why is the answer slow?** The system reads the relevant documents and composes an answer before
showing anything. Speed depends on the deployment's language model.

**Can I trust the answer?** It is built only from your organization's documents, and it will say so
rather than guess when it has nothing. Use the citations — click through and read the source.

**Why did my renamed conversation revert on another computer?** Rename, pin, duplicate and delete
are saved in your browser, not on the server.

**Can I upload a scanned document?** Yes, but it needs Document Intelligence processing enabled.
Without it, scans fail with "No extractable text found".

**Who can see my conversations?** Your conversation list is yours. Administrators can see queries
and answer snippets in the audit log, which exists so access can be reviewed.
