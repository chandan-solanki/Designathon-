# Database Design

Where data lives, in what shape, and why.

![Database ER](diagrams/database-er.png)
*Source: [`diagrams/database-er.drawio`](diagrams/database-er.drawio)*

---

## 1. Four stores, four jobs

| Store | Holds | Queried during |
| --- | --- | --- |
| Blob Storage / filesystem | Original uploaded bytes | Reindex only |
| Vector store (Chroma / Azure AI Search) | Chunk text, embedding, ACL tags | Every search and chat turn |
| Metadata store (SQLite / Cosmos DB) | Document records, chat sessions and messages, audit entries | Listing, history, audit |
| Browser `localStorage` | UI-only state with no backend equivalent | Client-side only |

The separation matters. The vector store is the only thing on the retrieval hot path; the metadata
store is never consulted to answer a question. That is why `acl_tags` is denormalized onto every
chunk — filtering must happen inside the vector query, not as a join afterwards.

`PROVIDER_METADATA_DB` (`sqlite` | `cosmos`) moves all three repositories together. They share one
connection, so splitting them would mean several connections to the same store for no benefit.

## 2. Logical schema

`app/domain/models/` is the single source of truth. Each adapter translates to its own physical
shape.

### Document

| Field | Type | Notes |
| --- | --- | --- |
| `id` | `str` | UUID, generated at upload |
| `filename` | `str` | As uploaded; validated against path separators |
| `content_type` | `str` | Client-supplied, or `application/octet-stream` |
| `storage_uri` | `str` | Blob or filesystem URI |
| `acl_tags` | `list[str]` | Groups permitted to retrieve this document's chunks |
| `status` | `DocumentStatus` | `uploaded` → `parsing` → `chunking` → `embedding` → `indexed`, or `failed` |
| `uploaded_by` | `str` | `UserContext.user_id` |
| `uploaded_at` | `datetime` | |
| `updated_at` | `datetime` | Advances on every status change |
| `error_message` | `str \| None` | Populated when `failed` |

### ChatSession / ChatMessage

| `ChatSession` | Type | | `ChatMessage` | Type |
| --- | --- | --- | --- | --- |
| `id` | `str` | | `id` | `str` |
| `user_id` | `str` | | `session_id` | `str` |
| `title` | `str \| None` | | `role` | `system`/`user`/`assistant` |
| `created_at` | `datetime` | | `content` | `str` |
| `updated_at` | `datetime` | | `citations` | `list[Citation]` |
| | | | `created_at` | `datetime` |

**`ChatMessage` carries no `user_id`.** Ownership is resolved through `ChatSession.user_id`. That
is exactly why `GET /chat/sessions/{id}/messages` checks the caller owns the session before
returning anything — the messages themselves cannot answer "whose is this?".

Citations are stored **on the assistant message**, so reopening a conversation restores its Sources
panel without re-running retrieval. It is a snapshot: if the underlying document is later deleted,
the stored citation still records what was cited at the time, which is the correct behaviour for an
audit trail.

### AuditEntry

| Field | Type | Populated for |
| --- | --- | --- |
| `id`, `user_id`, `action`, `timestamp` | | All |
| `resource_id` | `str \| None` | Document ID or chat session ID |
| `detail` | `str \| None` | Free-form summary |
| `query` | `str \| None` | `search.query`, `chat.query` |
| `rewritten_query` | `str \| None` | `chat.query` |
| `retrieved_chunk_ids` | `list[str]` | `search.query`, `chat.query` |
| `answer_snippet` | `str \| None` | `chat.query` (first 200 characters) |
| `latency_ms` | `float \| None` | `search.query`, `chat.query` |

One table for every action type, with nullable action-specific columns. The alternative — a table
per action — would make "everything user X did, in order" a union query, which is the most common
audit question.

## 3. SQLite (default)

SQLAlchemy 2.0 async ORM over aiosqlite. Models in `app/providers/local/sqlite_models.py`.

```sql
CREATE TABLE documents (
    id            TEXT PRIMARY KEY,
    filename      TEXT NOT NULL,
    content_type  TEXT NOT NULL,
    storage_uri   TEXT NOT NULL,
    acl_tags      JSON NOT NULL,
    status        TEXT NOT NULL,
    uploaded_by   TEXT NOT NULL,
    uploaded_at   DATETIME NOT NULL,
    updated_at    DATETIME NOT NULL,
    error_message TEXT
);

CREATE TABLE chat_sessions (
    id         TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL,      -- indexed
    title      TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);

CREATE TABLE chat_messages (
    id         TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES chat_sessions(id),   -- indexed
    role       TEXT NOT NULL,
    content    TEXT NOT NULL,
    citations  JSON NOT NULL,
    created_at DATETIME NOT NULL                             -- indexed
);

CREATE TABLE audit_log (
    id                  TEXT PRIMARY KEY,
    user_id             TEXT NOT NULL,   -- indexed
    action              TEXT NOT NULL,
    timestamp           DATETIME NOT NULL,   -- indexed
    resource_id         TEXT,
    detail              TEXT,
    query               TEXT,
    rewritten_query     TEXT,
    retrieved_chunk_ids JSON NOT NULL,
    answer_snippet      TEXT,
    latency_ms          FLOAT
);
```

Indexes match the access patterns: sessions by user, messages by session and time, audit by user
and time.

`acl_tags`, `citations` and `retrieved_chunk_ids` are JSON columns. They are read and written
whole, never queried by element — retrieval-time ACL filtering happens in the vector store, not
here — so a JSON column is the right shape and a join table would be pure overhead.

**Schema bootstrap** is deliberately synchronous:

```python
def create_all_sync(db_path: str) -> None:
    engine = create_engine(f"sqlite:///{db_path}")   # plain sqlite3 driver
    Base.metadata.create_all(engine)
```

`build_container()` runs during module import, and uvicorn imports the app *from inside its own
running event loop*. An `asyncio.run()`-based bootstrap works under pytest but raises "cannot be
called from a running event loop" under real uvicorn. DDL does not need to be async, so using the
sync driver sidesteps the problem instead of working around it.

`:memory:` gets a `StaticPool` so every session shares one connection — otherwise each checkout
would open a fresh, empty database.

**There are no migrations.** `create_all` creates missing tables and never alters existing ones. A
schema change today means deleting `backend/data/app.db` and re-ingesting. Alembic is the obvious
addition before any deployment that holds real data.

## 4. Cosmos DB

Four containers in one database (`AZURE_COSMOS_DATABASE`), constructed from
`AZURE_COSMOS_ENDPOINT` + `AZURE_COSMOS_KEY`.

| Container | Partition key | Why |
| --- | --- | --- |
| `documents` | `/id` | Documents are only ever looked up by ID. Own-partition-per-document mirrors a primary-key-only table. |
| `chat_sessions` | `/user_id` | "List my sessions" is the dominant query and becomes single-partition. |
| `chat_messages` | `/session_id` | One conversation is one partition, so history reads never fan out. |
| `audit_log` | `/user_id` | Per-user filtering is single-partition; the unfiltered admin listing is cross-partition by design. |

Partition keys were chosen from the actual query patterns rather than by convention. The one to
watch is `audit_log`: a heavily-skewed single user could create a hot partition, and the unfiltered
listing costs more RU as the log grows.

**Containers are created on first use** via `LazyCosmosContainer`
(`create_database_if_not_exists` → `create_container_if_not_exists`, guarded by an `asyncio.Lock`
and cached afterwards). A freshly provisioned, empty Cosmos account therefore works with no manual
setup — the same "just works" bar `create_all_sync` clears locally.

Datetimes are stored as ISO-8601 strings (`_cosmos_datetime.to_iso` / `from_iso`), since Cosmos has
no native datetime type.

`CosmosResourceNotFoundError` is translated to `DocumentNotFoundError` on `get`/`update_status`,
and swallowed on `delete` — matching the SQLite adapter's contract exactly, so a caller cannot tell
the two apart.

> **Deleting containers in the portal breaks a running backend** until they are recreated, because
> `LazyCosmosContainer` caches the proxy after first use. Restarting the backend re-creates them.

## 5. Vector store

Not a database in the relational sense, but the most important store on the read path.

Each indexed chunk carries: `id`, `document_id`, `document_name`, `text`, `chunk_index`,
`acl_tags`, `page`, `section`, `embedding`.

| Adapter | Filter mechanism |
| --- | --- |
| Chroma | `acl_tags` stored as a comma-joined string; over-fetch then application-side post-filter |
| Azure AI Search | OData `acl_tags/any(t: search.in(t, 'HR,AllEmployees', ','))` with `PRE_FILTER` |

The Azure index schema (created or updated on first use):

| Field | Type | Attributes |
| --- | --- | --- |
| `id` | String | key |
| `document_id` | String | filterable |
| `document_name` | String | searchable, filterable |
| `text` | String | searchable |
| `chunk_index` | Int32 | |
| `acl_tags` | Collection(String) | filterable |
| `page` | Int32 | filterable |
| `section` | String | searchable, filterable |
| `embedding` | Collection(Single) | searchable, 1536 dimensions, HNSW profile |

A semantic configuration over `document_name` + `text` is provisioned but not currently used —
queries are pure vector kNN, because `VectorSearchService.search()` receives only an embedding, not
the query text. See [SEARCH_PIPELINE.md](SEARCH_PIPELINE.md) §7.

**The 1536 dimensions are a constructor default matching `text-embedding-3-small`.** A 768-dimension
model such as `nomic-embed-text` will not index against it. Changing embedding models means
recreating the index and reindexing every document.

## 6. Browser storage

Not a server store, but part of the data model a maintainer needs to know about — several product
features live only here, because the backend has no endpoint for them.

| Key | Contents | Why client-only |
| --- | --- | --- |
| `rag.access_token`, `rag.user`, `rag.auth_method` | Session | — |
| `rag.conversation_overlay.{userId}` | Per-session `{ customTitle, pinned, hidden }` | No rename/pin/delete endpoint exists |
| `rag.local_sessions.{userId}` | Duplicated conversations (IDs prefixed `local-`) | No fork endpoint exists |
| `rag.search_history.recent.{userId}` | Last 15 searches, deduped | No history endpoint exists |
| `rag.search_history.saved.{userId}` | Saved searches | As above |
| `rag.user_settings` | Font size, compact mode, chat width, streaming speed | Browser-level preferences, deliberately not per-user |
| `rag.document_sizes` | `{ documentId: bytes }`, captured at upload | The API never returns a file size |
| `sidebar-collapsed` | Sidebar state | UI chrome |

Two consequences the UI discloses rather than hides:

- **"Deleting" a conversation only hides it on this device.** The dialog says so: the session and
  its audit trail remain on the server.
- **Storage usage is partial.** Sizes are only known for documents uploaded from this browser, and
  the dashboard card says "Known for N of M documents".

User-scoped keys are suffixed with the user ID so several personas on one browser — the normal
demo case — do not see each other's data.

## 7. Data lifecycle

**Create** — upload writes bytes to storage, one row to `documents`, and N chunks to the vector
store. A chat turn writes a session row on the first message and two message rows per turn. Every
action appends an audit entry.

**Read** — retrieval touches only the vector store. Listing touches only the metadata store.

**Update** — documents mutate only via `update_status`. Messages and audit entries are never
updated.

**Delete** — only documents can be deleted, and deletion removes vectors, then the blob, then the
metadata row. There is no endpoint to delete a chat session or an audit entry.

**Retention** — none. Nothing expires; the audit log grows without bound. A production deployment
needs a retention policy, which for Cosmos would most naturally be a TTL on `audit_log`.

## 8. Consistency

There are no transactions across stores. A delete that removes vectors and then fails before
removing metadata leaves an orphaned metadata row — which is why the order is vectors → blob →
metadata: the fail-safe direction is "no longer retrievable, but still listed", never "listed as
gone, but still answering questions".

Ingestion is similar: bytes and metadata are written before the pipeline runs, so a mid-pipeline
failure leaves a `failed` document the user can see and reindex, rather than nothing at all.

## 9. Known gaps

- **No migrations** on either backend.
- **No retention or archival** for the audit log.
- **No backup strategy documented** for local SQLite/Chroma (they are development stores).
- **No content-hash deduplication** — the same file can be stored twice.
- **Cross-store consistency is best-effort**, as described in §8.
- **Cosmos RU/s and indexing policy are left at defaults** — untuned for production load.
