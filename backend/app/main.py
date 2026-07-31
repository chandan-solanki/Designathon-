import logging

from fastapi import FastAPI

from app.api.v1 import health
from app.core.config import get_settings
from app.core.container import build_container

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(title="Enterprise RAG Knowledge Assistant API")

    settings = get_settings()
    app.state.settings = settings

    try:
        app.state.container = build_container(settings)
        app.state.provider_error = None
    except NotImplementedError as exc:
        app.state.container = None
        app.state.provider_error = str(exc)
        logger.warning("Provider wiring not yet implemented: %s", exc)

    app.include_router(health.router, prefix="/api/v1")

    return app


app = create_app()
