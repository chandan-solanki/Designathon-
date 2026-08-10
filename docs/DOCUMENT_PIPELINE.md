# Document Pipeline

What happens between a user choosing a file and that file becoming answerable.

![Upload sequence](diagrams/upload-sequence.png)
*Source: [`diagrams/upload-sequence.drawio`](diagrams/upload-sequence.drawio)*

---

## 1. Overview

```
Upload
  ↓
Blob Storage / filesystem      (original bytes, status: uploaded)
  ↓
Document Intelligence / pypdf  (status: parsing)
  ↓
Chunking                       (status: chunking)
  ↓
Embedding                      (status: embedding)
  ↓
Azure AI Search / Chroma       (index)
  ↓
Metadata repository            (status: indexed)
```

Implemented by `IngestionService` (`app/domain/services/ingestion_service.py`), which depends only
on interfaces: `StorageService`, `DocumentParserService`, `ChunkingService`, `EmbeddingService`,
`VectorSearchService`, `DocumentMetadataRepository`.

**The pipeline runs synchronously inside the HTTP request.** The response therefore carries the
real outcome — `indexed` or `failed` — rather than a meaningless "accepted". The trade-off is that
a large document holds a connection open for the duration; see §8.

## 2. Request validation

Before any work starts, `app/api/v1/documents.py` rejects bad input:

| Check | Failure |
| --- | --- |
| At least one non-blank ACL tag after trimming | `422 acl_tags is required — at least one tag must be provided.` |
| Filename present and not `.` / `..` | `422 A valid filename is required.` |
| No `/` or `\` in the filename | `422 Filename must not contain path separators.` |
| Extension in `{.pdf, .docx}` | `422 Unsupported file type '…' — only .docx, .pdf supported.` |
| Size ≤ 50 MB | `413 File exceeds the 50MB upload limit.` |

The path-separator check matters: the filename becomes part of the storage path
(`{document_id}/{filename}`). `LocalFilesystemStorageService` independently guards against path
escape, so this is defence in depth plus a clearer error.

ACL tags are mandatory by design. An untagged document would be either invisible to everyone or
visible to everyone; neither is a safe default, so the system refuses to guess.

## 3. Store the original bytes first

```python
document = Document(id=document_id, filename=filename, content_type=content_type,
                    storage_uri="", acl_tags=acl_tags, status=DocumentStatus.UPLOADED,
                    uploaded_by=uploaded_by, uploaded_at=now, updated_at=now)
document.storage_uri = await self._storage.upload(content, f"{document_id}/{filename}")
await self._doc_metadata.save(document)
```

Storage happens before parsing so that reindexing never needs the original upload again — the
bytes are already durable. The path is prefixed with the document ID so two uploads of the same
filename cannot collide.

## 4. Parse

`DocumentParserService.parse(content, filename) -> ParsedDocument`

```python
class ParsedTextBlock(BaseModel):
    text: str
    page: int | None = None
    section: str | None = None
    is_heading: bool = False

class ParsedDocument(BaseModel):
    filename: str
    blocks: list[ParsedTextBlock] = []
    has_extractable_text: bool
```

`has_extractable_text` is an explicit field rather than something inferred from an empty block
list, precisely so a genuinely empty document and a scanned page with no text layer are never
confused.

| Adapter | How |
| --- | --- |
| `LocalPdfParserService` | `pypdf` for PDFs, `python-docx` for DOCX. Word heading styles become `is_heading` blocks. |
| `AzureDocumentIntelligenceService` | `prebuilt-layout`. Uses paragraph roles to mark headings and to skip page furniture (headers, footers, page numbers). Handles scans via OCR. |

If `has_extractable_text` is `False` the pipeline stops and the document is marked `failed`:

> `No extractable text found in document (it may need OCR — Azure Document Intelligence handles this case; see roadmap §10).`

This is the intended path for `sample_docs/onboarding_checklist_scanned.pdf` under the local
parser, and the clearest reason to switch `PROVIDER_DOCUMENT_PARSER=azure`.

## 5. Chunk

`ChunkingService.chunk(...) -> list[Chunk]` — pure logic, no interface, because chunking does not
vary by provider.

```python
_ENCODING_NAME = "cl100k_base"
_TARGET_CHUNK_TOKENS = 650
_MAX_CHUNK_TOKENS = 800
_OVERLAP_TOKENS = 100
```

Two steps:

1. **Group blocks into sections.** A heading block starts a new section; body blocks accumulate
   into the current one. A document with no headings degrades gracefully to a single section.
2. **Window within each section.** A section of ≤ 800 tokens is emitted whole. Longer sections get
   a 650-token sliding window advancing by 550 tokens, giving 100 tokens of overlap.

**Chunks never span a section boundary.** A retrieved chunk is therefore always internally
coherent and attributable to one heading — which is what makes `section_heading` meaningful in a
citation.

The overlap exists so a sentence sitting on a window boundary still appears intact in one of the
two chunks, and does not become unretrievable by being split.

Each `Chunk` carries `document_id`, `document_name`, `text`, `chunk_index`, `acl_tags`, `page` and
`section`. **`acl_tags` is copied onto every chunk** — this is what makes filtering possible inside
the vector store, without a join back to document metadata at query time.

If chunking produces nothing, the document is marked `failed` with
`No chunks produced from parsed content.`

## 6. Embed

```python
embeddings = await self._embedder.embed([chunk.text for chunk in chunks])
embedded_chunks = [EmbeddedChunk(**chunk.model_dump(), embedding=embedding)
                   for chunk, embedding in zip(chunks, embeddings, strict=True)]
```

All chunk texts go in one call so adapters can batch. `strict=True` on the zip means a provider
returning the wrong number of vectors is a loud error rather than silent misalignment of
embeddings to text — the kind of bug that would otherwise show up much later as inexplicably bad
retrieval.

| Adapter | Model | Dimensions |
| --- | --- | --- |
| `OllamaEmbeddingService` | `nomic-embed-text` (default) | 768 |
| `OpenAIEmbeddingService` | `text-embedding-3-small` (default) | 1536 |
| `AzureOpenAIEmbeddingService` | Your `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Deployment-dependent |

The OpenAI and Azure OpenAI adapters cache embeddings by content hash within the process; the
Ollama adapter does not (see [PERFORMANCE.md](PERFORMANCE.md) §1).

> **Dimensions must match the index.** `AzureAISearchService` provisions its vector field at 1536
> dimensions by default, matching `text-embedding-3-small`. Pointing a 768-dimension embedding
> model at that index will fail at index time. Switching embedding models means rebuilding the
> index and reindexing every document.

## 7. Index and finalize

`VectorSearchService.index(chunks)` writes text, embedding, `acl_tags`, and the page/section
metadata used to build citations.

| Adapter | Behaviour |
| --- | --- |
| `ChromaVectorSearchService` | Persists to `LOCAL_CHROMA_DIR`. `acl_tags` is stored as a comma-joined string (Chroma metadata must be scalar), and filtering is an application-side post-filter over an over-fetched candidate set. |
| `AzureAISearchService` | Creates or updates the index on first use. `acl_tags` is a filterable string collection; queries use an OData `search.in` filter with `PRE_FILTER` mode. |

The document is then marked `indexed` and the pipeline is done.

## 8. Status model and failure handling

```
uploaded → parsing → chunking → embedding → indexed
                 ↘        ↘         ↘
                        failed
```

`DocumentStatus` values: `uploaded`, `parsing`, `chunking`, `embedding`, `indexed`, `failed`.

Every transition is persisted, so the Documents page can poll and show real progress. The frontend
polls `GET /api/v1/documents` every 3 seconds while any document is in a non-terminal state, and
stops when all are `indexed` or `failed`.

Two distinct failure kinds:

**Expected failures** (no extractable text, no chunks) set `failed` with a specific message and
return normally. The HTTP response is a `201` whose `status` is `failed`. These are data problems,
not system errors.

**Unexpected failures** (provider exceptions) are caught, mark the document `failed` with the
exception message, and re-raise:

```python
except Exception as exc:
    logger.error("Ingestion pipeline failed", exc_info=True, extra={"document_id": document_id})
    await self._doc_metadata.update_status(document_id, DocumentStatus.FAILED, error_message=str(exc))
    raise
```

The record is always kept. A failed document remains visible with its reason, and can be reindexed
after the underlying cause is fixed — as opposed to vanishing and leaving the user with nothing to
act on.

## 9. Reindex

`POST /api/v1/documents/{id}/reindex` re-runs parse → chunk → embed → index from the stored bytes:

```python
document = await self._doc_metadata.get(document_id)
content = await self._storage.download(document.storage_uri)
await self._vector_search.delete_by_document(document_id)   # purge before re-adding
await self._run_pipeline(...)
```

The purge is the important detail. Chunk IDs are freshly generated UUIDs, so without deleting
first, a reindex whose section boundaries shifted would leave the old chunks in the index forever —
retrievable, stale, and impossible to attribute.

Reindex is the recovery path after: switching parser or embedding provider, fixing a scanned
document, or a transient provider outage during the original upload.

## 10. Deletion

`DELETE /api/v1/documents/{id}` removes all three artifacts, in this order:

1. Vectors (`vector_search.delete_by_document`)
2. Stored file (`storage.delete`)
3. Metadata (`doc_metadata.delete`)

Vectors first: if a later step fails, the document is no longer retrievable, which is the
fail-safe direction. Deleting a missing blob or missing vectors is a no-op, so a partially-failed
delete can simply be retried.

## 11. What is not implemented

- **No background processing.** No queue, no worker, no job status endpoint. Ingestion is
  synchronous, which is the main scaling limit — a very large PDF can approach a proxy or gateway
  timeout. Moving `_run_pipeline` behind a queue is the natural next step, and the status model
  already supports it.
- **No content-based deduplication.** The UI warns when a filename already exists, but the backend
  computes no content hash and will happily store the same document twice.
- **No incremental update.** Reindex reprocesses the whole document.
- **No page-image or table extraction beyond text.** Document Intelligence returns table structure;
  the current parser flattens everything to text blocks.
