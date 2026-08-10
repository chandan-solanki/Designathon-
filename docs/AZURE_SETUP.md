# Azure Setup

Provisioning each Azure service and mapping it to the settings that consume it.

Each service maps to exactly one port, so they can be adopted **one at a time** — Azure OpenAI for
generation while still using local Chroma, for example. That incrementality is the point of the
provider pattern.

> The Azure resources for this project were created manually through the portal. There is **no
> infrastructure-as-code** — `infra/` contains only a `.gitkeep`. Everything below is a manual or
> CLI procedure.

---

## 1. Prerequisites

- An Azure subscription with permission to create resources.
- Azure CLI (`az login`) or portal access.
- Approved access to Azure OpenAI (it requires a request on some subscriptions).

```bash
az group create --name rag-knowledge-assistant --location eastus
```

Keep every resource in one region — cross-region calls between the app and its stores add latency
to every request.

## 2. Which switch needs which service

| Switch | Value | Service | Required settings |
| --- | --- | --- | --- |
| `PROVIDER_STORAGE` | `azure` | Blob Storage | `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_CONTAINER_NAME` |
| `PROVIDER_DOCUMENT_PARSER` | `azure` | Document Intelligence | `AZURE_DOCINTEL_ENDPOINT`, `AZURE_DOCINTEL_API_KEY` |
| `PROVIDER_EMBEDDING` | `azure` | Azure OpenAI | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` |
| `PROVIDER_LLM` | `azure` | Azure OpenAI | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_CHAT_DEPLOYMENT` |
| `PROVIDER_VECTOR_SEARCH` | `azure` | AI Search | `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_API_KEY`, `AZURE_SEARCH_INDEX_NAME` |
| `PROVIDER_METADATA_DB` | `cosmos` | Cosmos DB | `AZURE_COSMOS_ENDPOINT`, `AZURE_COSMOS_KEY`, `AZURE_COSMOS_DATABASE` |
| `PROVIDER_IDENTITY` | `entra` | Entra ID | `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` |

A switch set to an Azure value with its settings blank raises `ConfigurationError` at startup. The
app still boots and reports the exact missing variables through `GET /api/v1/health` — which makes
`/health` the fastest way to validate configuration.

## 3. Azure OpenAI

Provides both embeddings and chat completions — two deployments in one resource.

```bash
az cognitiveservices account create \
  --name rag-openai --resource-group rag-knowledge-assistant \
  --kind OpenAI --sku S0 --location eastus
```

Then, in Azure AI Foundry / the portal, create two deployments:

| Purpose | Model | Setting |
| --- | --- | --- |
| Embeddings | `text-embedding-3-small` | `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` |
| Chat | `gpt-4o-mini` (or similar) | `AZURE_OPENAI_CHAT_DEPLOYMENT` |

The settings take the **deployment name you chose**, not the model name — they are frequently
different.

```bash
AZURE_OPENAI_ENDPOINT=https://rag-openai.openai.azure.com/
AZURE_OPENAI_API_KEY=<key>
AZURE_OPENAI_CHAT_DEPLOYMENT=<your-chat-deployment-name>
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=<your-embedding-deployment-name>
```

> **`text-embedding-3-small` produces 1536-dimension vectors, which is what
> `AzureAISearchService` provisions its index for.** Choosing a different embedding model means
> passing matching `embedding_dimensions` when constructing the service and recreating the index.
> Mismatched dimensions fail at index time.

Watch the tokens-per-minute quota on each deployment: ingesting a large document embeds every chunk
in one call, which is the most likely thing to hit a rate limit.

## 4. Azure AI Search

```bash
az search service create \
  --name rag-search --resource-group rag-knowledge-assistant \
  --sku basic --location eastus
```

The Free tier works for a demo but caps index count and size; Basic is the realistic minimum.

```bash
AZURE_SEARCH_ENDPOINT=https://rag-search.search.windows.net
AZURE_SEARCH_API_KEY=<admin-key>          # admin key: the app creates and writes the index
AZURE_SEARCH_INDEX_NAME=rag-chunks
```

**Do not create the index by hand.** `AzureAISearchService._ensure_index()` calls
`create_or_update_index()` on first use with the correct schema:

| Field | Type | Attributes |
| --- | --- | --- |
| `id` | String | key |
| `document_id` | String | filterable |
| `document_name` | String | searchable, filterable |
| `text` | String | searchable |
| `chunk_index` | Int32 | |
| `acl_tags` | Collection(String) | filterable — this is what security trimming uses |
| `page` | Int32 | filterable |
| `section` | String | searchable, filterable |
| `embedding` | Collection(Single) | searchable, 1536 dims, HNSW profile |

A semantic configuration over `document_name` + `text` is also created but not currently queried —
see [SEARCH_PIPELINE.md](SEARCH_PIPELINE.md) §7.

> **The schema is applied once per process.** If the index is deleted or altered in the portal
> while the app is running, the app keeps using its cached handle and queries fail with
> `CannotSearchWithoutSearchableFields` or similar. Restart the backend to re-apply the schema, then
> reindex the documents.

## 5. Azure Blob Storage

```bash
az storage account create \
  --name ragstorageaccount --resource-group rag-knowledge-assistant \
  --location eastus --sku Standard_LRS
az storage container create --name documents --account-name ragstorageaccount
```

```bash
AZURE_STORAGE_CONNECTION_STRING="DefaultEndpointsProtocol=https;AccountName=…;AccountKey=…;EndpointSuffix=core.windows.net"
AZURE_STORAGE_CONTAINER_NAME=documents
```

> This must be the **full connection string**, not just the account key. Supplying only the key
> produces `ValueError: Connection string missing required connection details.` at startup. Copy it
> from **Access keys → Connection string** in the portal.

The container is created on first use if it does not exist, so the `az storage container create`
step is optional.

## 6. Azure AI Document Intelligence

```bash
az cognitiveservices account create \
  --name rag-docintel --resource-group rag-knowledge-assistant \
  --kind FormRecognizer --sku S0 --location eastus
```

```bash
AZURE_DOCINTEL_ENDPOINT=https://rag-docintel.cognitiveservices.azure.com/
AZURE_DOCINTEL_API_KEY=<key>
```

Uses the `prebuilt-layout` model, reading paragraph roles to identify headings and to skip page
furniture (headers, footers, page numbers). **This is the upgrade that makes scanned documents
work** — the local pypdf parser marks them `failed` with "No extractable text found", while
Document Intelligence OCRs them.

## 7. Azure Cosmos DB

```bash
az cosmosdb create \
  --name rag-cosmos --resource-group rag-knowledge-assistant \
  --kind GlobalDocumentDB --locations regionName=eastus
az cosmosdb sql database create \
  --account-name rag-cosmos --resource-group rag-knowledge-assistant --name ragdb
```

```bash
AZURE_COSMOS_ENDPOINT=https://rag-cosmos.documents.azure.com:443/
AZURE_COSMOS_KEY=<primary-key>
AZURE_COSMOS_DATABASE=ragdb
```

> The repositories are constructed from the **endpoint + key** pair.
> `COSMOS_DB_CONNECTION_STRING` and `COSMOS_DB_DATABASE_NAME` also appear in `.env.example`; they
> predate this implementation and are **not read**. Leave them blank.

Containers are created on first use with these partition keys:

| Container | Partition key |
| --- | --- |
| `documents` | `/id` |
| `chat_sessions` | `/user_id` |
| `chat_messages` | `/session_id` |
| `audit_log` | `/user_id` |

**Do not create them manually with different partition keys** — a mismatch causes silent lookup
failures, because Cosmos genuinely scopes reads by partition. If you delete a container in the
portal, restart the backend so it is recreated (the container handle is cached after first use).

## 8. Microsoft Entra ID

Only needed for `PROVIDER_IDENTITY=entra`.

1. **App registration** — Azure AD → App registrations → New registration. Supported account
   types: single tenant (typical).
2. **Platform** — add a **Single-page application** platform with redirect URI
   `http://localhost:3000` for development, plus your production URL.
3. **Token configuration** — add the **groups** claim (security groups) to the **ID token**. Without
   it, every user authenticates with an empty group list and retrieves nothing.
4. **API permissions** — `User.Read` (delegated) is present by default and is sufficient.

```bash
# backend
PROVIDER_IDENTITY=entra
AZURE_TENANT_ID=<tenant-guid>
AZURE_CLIENT_ID=<application-client-id>

# frontend
NEXT_PUBLIC_AUTH_MODE=entra
NEXT_PUBLIC_ENABLE_DEV_LOGIN=false
NEXT_PUBLIC_AZURE_TENANT_ID=<tenant-guid>
NEXT_PUBLIC_AZURE_CLIENT_ID=<same-client-id>
NEXT_PUBLIC_AZURE_REDIRECT_URI=https://your-app-domain
```

`AZURE_CLIENT_ID` must be identical on both sides — the backend validates it as the token audience.
The backend never needs `AZURE_CLIENT_SECRET`; it validates tokens rather than acquiring them.

**Then map groups to ACL tags.** Entra emits group **object IDs**, not display names, whereas
documents are tagged with names like `HR`. Either tag documents with the object IDs or add a
mapping step. This is the most common cause of "Entra users retrieve nothing" — and it fails
closed, so it is safe but silent.

See [AUTHENTICATION.md](AUTHENTICATION.md) §10.

## 9. Azure Key Vault (optional)

```bash
az keyvault create --name rag-keyvault --resource-group rag-knowledge-assistant --location eastus
az keyvault secret set --vault-name rag-keyvault --name AZURE-OPENAI-API-KEY --value "<key>"
```

```bash
AZURE_KEY_VAULT_URL=https://rag-keyvault.vault.azure.net/
```

When set, `get_settings()` calls `load_secrets_into_env()` first, which loads secrets into the
process environment via `DefaultAzureCredential` — managed identity in Azure, `az login` locally —
before `Settings` reads them. A secret from Key Vault is therefore indistinguishable from one in
`.env` to the rest of the application.

Leave blank for local development.

## 10. Application Insights

```bash
AZURE_APPLICATIONINSIGHTS_CONNECTION_STRING=…   # accepted as APPLICATIONINSIGHTS_CONNECTION_STRING
```

> **Not currently wired up.** The setting is accepted, but nothing is instrumented against it and no
> telemetry SDK is installed on either side. The backend emits structured JSON logs to stdout;
> shipping those to a log sink is the practical option today.

## 11. Switching over

Flip the switches incrementally, checking `/health` after each step.

```bash
# 1. Storage + parsing (unlocks scanned documents)
PROVIDER_STORAGE=azure
PROVIDER_DOCUMENT_PARSER=azure

# 2. Embeddings + generation
PROVIDER_EMBEDDING=azure
PROVIDER_LLM=azure

# 3. Vector search
PROVIDER_VECTOR_SEARCH=azure

# 4. Metadata
PROVIDER_METADATA_DB=cosmos

# 5. Identity (last — it changes how you sign in)
PROVIDER_IDENTITY=entra
```

```bash
curl http://localhost:8000/api/v1/health
# → {"status":"ok","providers_configured":true,"detail":null}
```

**Changing the embedding provider or vector store means reindexing every document.** Vectors do not
migrate: embeddings from a different model are not comparable, and Chroma's contents are not
transferred to Azure AI Search. Re-upload, or reindex each document via
`POST /api/v1/documents/{id}/reindex` (which re-embeds from the stored bytes) — note that reindex
requires the document metadata to still exist, so switching `PROVIDER_METADATA_DB` at the same time
means starting from a re-upload.

**Retune `RETRIEVAL_NO_MATCH_THRESHOLD`.** It was tuned against Chroma cosine similarity. Azure AI
Search scores are on a similar scale but not identical — use the Search Explorer to inspect real
scores and set the floor accordingly.

## 12. Cost notes

Roughly, in ascending order of surprise:

- **Azure OpenAI** — per token. Embeddings are cheap and one-off per chunk; chat is the recurring
  cost. Note that a conversation with history makes **two** calls per turn (rewrite + answer).
- **AI Search** — a fixed hourly tier cost, not per query.
- **Cosmos DB** — provisioned RU/s or serverless. The audit log grows without bound and has no
  retention policy; that is the item most likely to creep.
- **Blob Storage** — negligible at document scale.
- **Document Intelligence** — per page. OCR on large scanned documents is the one to watch.

Cost controls that fit this design: keep `RETRIEVAL_TOP_K` modest (5 by default) since every
retrieved chunk enters the prompt; keep `HISTORY_TOKEN_BUDGET` bounded; and add a Cosmos TTL on
`audit_log`.

## 13. Verifying

```bash
curl http://localhost:8000/api/v1/health          # providers_configured: true

# Upload → the pipeline exercises storage, parser, embedding and vector search
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@sample_docs/it_security_policy.pdf" -F "acl_tags=AllEmployees"
# → "status": "indexed"

# Search → exercises embedding + vector search + ACL filtering
curl -X POST http://localhost:8000/api/v1/search \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"query":"password policy"}'

# Chat → exercises everything, including the LLM
curl -N -X POST http://localhost:8000/api/v1/chat \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"message":"What is the password policy?"}'
```

Then confirm persistence: the document appears in `GET /api/v1/documents`, the turn appears in
`GET /api/v1/admin/audit-log`, and — with `PROVIDER_METADATA_DB=cosmos` — the items are visible in
Cosmos Data Explorer.

Failure symptoms are catalogued in [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
