import logging

from fastapi import FastAPI

from app.api.v1 import admin, auth, chat, documents, health, search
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
    except Exception as exc:  # noqa: BLE001 - see comment below
        # Broad on purpose during the multi-sprint provider-wiring rollout
        # (Sprints 3-8): build_container() is expected to fail for entirely
        # legitimate reasons until every provider exists (NotImplementedError
        # for unwired fields), but a partially-configured local provider can
        # also fail at construction time (e.g. AsyncOpenAI() raises if
        # OPENAI_API_KEY isn't set yet). Either way the app must still boot
        # so /health can report status instead of crash-looping. Once wiring
        # is complete (post-Sprint 8) this should narrow to only the
        # exceptions real providers can actually raise.
        app.state.container = None
        app.state.provider_error = str(exc)
        logger.warning("Provider wiring not yet complete: %s", exc)

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(documents.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(search.router, prefix="/api/v1")
    app.include_router(chat.router, prefix="/api/v1")

    return app


app = create_app()
