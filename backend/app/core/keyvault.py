"""Optional Azure Key Vault secret loading (roadmap Sprint 15 §7).

Secrets belong in Key Vault, never in code or committed config — this
module is the one place that talks to Key Vault, invoked once at process
startup (see get_settings() below) before Settings() reads the
environment. Local dev never sets AZURE_KEY_VAULT_URL, so this is a
no-op there and Settings() falls back to .env exactly as it did before
this sprint.

A secret named e.g. "AZURE-OPENAI-API-KEY" in the vault (Key Vault
secret names can't contain '_') is loaded into the process environment
as AZURE_OPENAI_API_KEY — the same name Settings already reads via
pydantic-settings. An explicit environment/.env value always wins over
Key Vault, so this only fills in what's missing.
"""

import logging
import os

from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient

logger = logging.getLogger(__name__)

_ENV_VAR = "AZURE_KEY_VAULT_URL"


def load_secrets_into_env(vault_url: str | None = None) -> None:
    """Fetches every enabled secret from the vault at `vault_url` (or the
    AZURE_KEY_VAULT_URL env var, if not passed) into os.environ. A no-op
    when no vault URL is configured.

    Never raises — a Key Vault outage or bad credential here must not
    crash the whole process at import time, before build_container() even
    gets a chance to apply its own ConfigurationError graceful-degradation
    path (see app/main.py's create_app()). Whatever's already in the
    environment is used as-is; if that's still incomplete, the normal
    ConfigurationError path in app/core/container.py's _build_* functions
    catches it exactly like any other missing-config case.
    """
    url = vault_url or os.environ.get(_ENV_VAR, "")
    if not url:
        return

    try:
        credential = DefaultAzureCredential()
        client = SecretClient(vault_url=url, credential=credential)
        loaded = 0
        for prop in client.list_properties_of_secrets():
            if prop.name is None or prop.enabled is False:
                continue
            env_name = prop.name.upper().replace("-", "_")
            if env_name in os.environ:
                continue
            secret = client.get_secret(prop.name)
            if secret.value is not None:
                os.environ[env_name] = secret.value
                loaded += 1
        logger.info(
            "Loaded secrets from Azure Key Vault",
            extra={"vault_url": url, "secret_count": loaded},
        )
    except Exception:  # broad on purpose - see docstring: must never be fatal
        logger.error(
            "Failed to load secrets from Azure Key Vault", exc_info=True, extra={"vault_url": url}
        )
