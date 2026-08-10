// Which provider set the backend is running, so the dashboard's service panel
// names the services actually in use instead of guessing.
//
// This has to be declared rather than detected: GET /health returns
// {status, providers_configured, detail} and nothing about which adapters were
// wired, and the API contract is frozen for this sprint. So the operator
// states it here, the same way NEXT_PUBLIC_AUTH_MODE states which login
// methods to offer. Getting it wrong mislabels the panel — it cannot make an
// unhealthy backend look healthy, since every status below comes from the real
// /health response.

export type ProviderProfile = "azure" | "local";

/** Capability keys map 1:1 to the backend's nine ports (docs/ARCHITECTURE.md). */
export type CapabilityKey =
  | "generation"
  | "retrieval"
  | "storage"
  | "metadata"
  | "parsing"
  | "identity";

export interface ServiceDescriptor {
  key: CapabilityKey;
  /** The service as an operator would name it in the portal. */
  name: string;
  /** What it does in this system, in the product's own vocabulary. */
  capability: string;
  /** Backend env var that selects this adapter, shown in the row's tooltip. */
  envVar: string;
}

const AZURE_SERVICES: ServiceDescriptor[] = [
  {
    key: "generation",
    name: "Azure OpenAI",
    capability: "Answer generation and embeddings",
    envVar: "PROVIDER_LLM / PROVIDER_EMBEDDING",
  },
  {
    key: "retrieval",
    name: "Azure AI Search",
    capability: "Vector index and security-trimmed retrieval",
    envVar: "PROVIDER_VECTOR_SEARCH",
  },
  {
    key: "storage",
    name: "Azure Blob Storage",
    capability: "Original document bytes",
    envVar: "PROVIDER_STORAGE",
  },
  {
    key: "metadata",
    name: "Azure Cosmos DB",
    capability: "Document metadata, chat history, audit log",
    envVar: "PROVIDER_METADATA_DB",
  },
  {
    key: "parsing",
    name: "Azure AI Document Intelligence",
    capability: "Text and layout extraction, including scans",
    envVar: "PROVIDER_DOCUMENT_PARSER",
  },
  {
    key: "identity",
    name: "Microsoft Entra ID",
    capability: "Token validation and group claims",
    envVar: "PROVIDER_IDENTITY",
  },
];

const LOCAL_SERVICES: ServiceDescriptor[] = [
  {
    key: "generation",
    name: "Ollama",
    capability: "Answer generation and embeddings",
    envVar: "PROVIDER_LLM / PROVIDER_EMBEDDING",
  },
  {
    key: "retrieval",
    name: "ChromaDB",
    capability: "Vector index and security-trimmed retrieval",
    envVar: "PROVIDER_VECTOR_SEARCH",
  },
  {
    key: "storage",
    name: "Local filesystem",
    capability: "Original document bytes",
    envVar: "PROVIDER_STORAGE",
  },
  {
    key: "metadata",
    name: "SQLite",
    capability: "Document metadata, chat history, audit log",
    envVar: "PROVIDER_METADATA_DB",
  },
  {
    key: "parsing",
    name: "pypdf · python-docx",
    capability: "Text extraction from PDF and Word",
    envVar: "PROVIDER_DOCUMENT_PARSER",
  },
  {
    key: "identity",
    name: "Mock identity provider",
    capability: "Seeded personas and group claims",
    envVar: "PROVIDER_IDENTITY",
  },
];

export function getProviderProfile(): ProviderProfile {
  return process.env.NEXT_PUBLIC_PROVIDER_PROFILE === "azure" ? "azure" : "local";
}

export function getServices(profile: ProviderProfile = getProviderProfile()): ServiceDescriptor[] {
  return profile === "azure" ? AZURE_SERVICES : LOCAL_SERVICES;
}

export function getEnvironmentLabel(profile: ProviderProfile = getProviderProfile()): string {
  return profile === "azure" ? "Azure" : "Local";
}
