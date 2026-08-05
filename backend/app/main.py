import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.error_handlers import register_exception_handlers
from app.api.v1 import admin, auth, chat, documents, health, search
from app.core.config import get_settings
from app.core.container import build_container
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.domain.exceptions import ConfigurationError

# Runs once, at import time, before build_container() or anything else in
# this process logs — see core/logging.py's docstring for why this must be
# first and why it never clears handlers already on the root logger.
configure_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Startup/shutdown logging only (roadmap Sprint 14 §3) — provider
    wiring itself already happened synchronously in create_app() below, so
    by the time this runs the app is either fully ready or already
    reporting a degraded /health; this just records the transition."""
    logger.info(
        "Application startup complete",
        extra={"providers_configured": app.state.container is not None},
    )
    yield
    logger.info("Application shutdown")


def create_app() -> FastAPI:
    app = FastAPI(title="Enterprise RAG Knowledge Assistant API", lifespan=_lifespan)

    settings = get_settings()
    app.state.settings = settings

    try:
        app.state.container = build_container(settings)
        app.state.provider_error = None
    except (NotImplementedError, ConfigurationError) as exc:
        # Narrowed (roadmap Sprint 14 §1/§4) from a previous bare
        # `except Exception` now that every local provider switch is fully
        # wired (as of Sprint 9) — the only *expected* failure modes left
        # are a PROVIDER_*=azure/cosmos/entra switch that isn't implemented
        # yet (NotImplementedError, see core/container.py's _build_*
        # functions) and missing required settings for the active local
        # switch (ConfigurationError, same file, e.g. no DEV_JWT_SECRET
        # with PROVIDER_IDENTITY=mock). Both degrade gracefully: the app
        # still boots so /health can report status and get_container()
        # raises a clean 503 instead of crash-looping the whole process.
        # Anything else is a genuine bug and should fail startup loudly
        # rather than be swallowed here.
        app.state.container = None
        app.state.provider_error = str(exc)
        logger.warning(
            "Provider wiring incomplete or misconfigured: %s",
            exc,
            extra={"error_type": type(exc).__name__},
        )

    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(documents.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(search.router, prefix="/api/v1")
    app.include_router(chat.router, prefix="/api/v1")

    return app


app = create_app()
