from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.keyvault import load_secrets_into_env


class Settings(BaseSettings):
    """App configuration, loaded from environment variables / .env.

    Field names mirror backend/.env.example. The PROVIDER_* fields use
    Literal types so an invalid provider name fails validation at startup
    instead of surfacing as a runtime AttributeError deep in the container.

    This class deliberately does *not* validate that a required value
    (e.g. DEV_JWT_SECRET, OPENAI_API_KEY) is non-empty for the currently
    selected PROVIDER_* switch — Settings() must always construct
    successfully, even with an incomplete .env, so the app can still boot
    and report its real status via /health (see app/main.py's
    create_app()). That "fail fast, but don't crash the process" check
    lives in app/core/container.py's _build_* functions instead (roadmap
    Sprint 14 §4/§1), which raise ConfigurationError — caught in main.py
    and surfaced through /health + a 503 from get_container(), the same
    graceful-degradation path an unimplemented PROVIDER_*=azure switch
    already takes.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Provider switches -------------------------------------------------
    provider_storage: Literal["local", "azure"] = "local"
    provider_document_parser: Literal["local", "azure"] = "local"
    provider_embedding: Literal["openai", "ollama", "azure"] = "openai"
    provider_llm: Literal["openai", "ollama", "azure"] = "openai"
    provider_vector_search: Literal["local", "azure"] = "local"
    provider_metadata_db: Literal["sqlite", "cosmos"] = "sqlite"
    provider_identity: Literal["mock", "entra"] = "mock"

    # --- App -----------------------------------------------------------
    app_env: str = "development"

    # --- Local providers -----------------------------------------------
    local_upload_dir: str = "./data/uploads"
    local_chroma_dir: str = "./data/chroma"
    sqlite_db_path: str = "./data/app.db"
    dev_jwt_secret: str = ""

    # --- OpenAI (non-Azure) ----------------------------------------------
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    # --- Ollama (local, offline alternative to OpenAI embeddings + chat) ---
    ollama_base_url: str = "http://localhost:11434"
    ollama_embedding_model: str = "nomic-embed-text"
    ollama_chat_model: str = "qwen2.5:3b"

    # --- Retrieval / chat constants ----------------------------------------
    retrieval_top_k: int = 5
    retrieval_no_match_threshold: float = 0.50
    history_max_turns: int = 10
    history_token_budget: int = 2000

    # --- Azure OpenAI --------------------------------------------------
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_chat_deployment: str = ""
    azure_openai_embedding_deployment: str = ""

    # --- Azure AI Search -------------------------------------------------
    azure_search_endpoint: str = ""
    azure_search_api_key: str = ""
    azure_search_index_name: str = ""

    # --- Azure AI Document Intelligence -------------------------------------
    azure_docintel_endpoint: str = ""
    azure_docintel_api_key: str = ""

    # --- Azure Blob Storage ----------------------------------------------
    azure_storage_connection_string: str = ""
    azure_storage_container_name: str = ""

    # --- Azure Cosmos DB -------------------------------------------------
    # cosmos_db_connection_string/cosmos_db_database_name predate Sprint 15
    # (CLAUDE.md's original, pre-implementation env var sketch) and are
    # kept but unused by CosmosDocumentRepository et al., which use the
    # endpoint+key fields below instead (roadmap Sprint 15 §9) — see
    # docs/IMPLEMENTATION_ROADMAP.md Sprint 15 deliverables for why both
    # exist rather than one being renamed.
    cosmos_db_connection_string: str = ""
    cosmos_db_database_name: str = ""
    azure_cosmos_endpoint: str = ""
    azure_cosmos_key: str = ""
    azure_cosmos_database: str = ""

    # --- Azure Entra ID --------------------------------------------------
    azure_tenant_id: str = ""
    azure_client_id: str = ""
    azure_client_secret: str = ""

    # --- Azure Key Vault (roadmap Sprint 15 §7) -----------------------------
    # Set only in deployed environments; local dev leaves this blank and
    # get_settings() below skips Key Vault entirely. See app/core/keyvault.py.
    azure_key_vault_url: str = ""

    # --- Monitoring ------------------------------------------------------
    applicationinsights_connection_string: str = ""


@lru_cache
def get_settings() -> Settings:
    # Runs once (lru_cache) before Settings() reads the environment, so a
    # secret pulled from Key Vault is visible to the fields above exactly
    # like one set in .env (roadmap Sprint 15 §7). No-ops locally, where
    # AZURE_KEY_VAULT_URL is never set.
    load_secrets_into_env()
    return Settings()
