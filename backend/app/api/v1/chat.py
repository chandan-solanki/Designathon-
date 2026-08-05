import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import get_chat_service, get_container
from app.core.container import ProviderContainer
from app.core.security import get_current_user
from app.domain.exceptions import ConversationNotFoundError
from app.domain.models.chat import ChatAnswer, MessageRole
from app.domain.models.citation import Citation
from app.domain.models.user import UserContext
from app.domain.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])

# Post-hoc chunk size for replaying ChatService's already-buffered answer
# (see roadmap §17: citations are validated against the full answer
# server-side before anything is sent, so there is no real per-token LLM
# stream to relay) as a sequence of SSE "token" events. Character-based so
# concatenating every emitted chunk always losslessly reconstructs the
# original answer text, regardless of whitespace/punctuation.
_STREAM_CHUNK_CHARS = 40

# GET /chat/sessions/{id}/messages default/max page size — same bounds as
# GET /admin/audit-log (app/api/v1/admin.py).
_DEFAULT_MESSAGES_LIMIT = 100
_MAX_MESSAGES_LIMIT = 1000


class ChatRequest(BaseModel):
    # Swagger UI's "Try it out" panel pre-fills every declared field with a
    # generic type-based placeholder (e.g. "string") regardless of whether
    # it's required — without an explicit example, that placeholder was
    # getting submitted literally as session_id, silently merging unrelated
    # dev-testing conversations into one "string" session. The example
    # below is a first-message request with session_id omitted entirely, so
    # Swagger's default request body demonstrates the intended usage
    # instead of suggesting a fake id.
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"message": "Explain the remote work policy."},
                {
                    "message": "What about managers?",
                    "session_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                },
            ]
        }
    )

    message: str = Field(min_length=1, max_length=8000)
    session_id: str | None = Field(
        default=None,
        description=(
            "Omit on the first message of a new conversation — the backend "
            "generates one and returns it in the response. Pass that same "
            "value back on follow-up messages to continue the conversation."
        ),
    )


class CitationResponse(BaseModel):
    document_id: str
    filename: str
    page_number: int | None = None
    section_heading: str | None = None


class ChatSessionResponse(BaseModel):
    id: str
    title: str | None = None
    created_at: datetime
    updated_at: datetime


class ChatMessageResponse(BaseModel):
    id: str
    role: MessageRole
    content: str
    citations: list[CitationResponse]
    created_at: datetime


@router.post("")
async def chat(
    request: ChatRequest,
    chat_service: Annotated[ChatService, Depends(get_chat_service)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> StreamingResponse:
    """Question -> SearchService -> PromptBuilder -> LLMService -> grounded
    answer + citations (see Sprint 7 roadmap), streamed back over SSE
    (roadmap Sprint 10): an `event: token` per answer chunk, followed by one
    terminal `event: citations` carrying the citation footer + session_id.
    Conversation-history persistence and audit logging happen inside
    ChatService. `session_id` is optional on the first message of a
    conversation — a fresh one is minted here and returned in the final
    event for the caller to reuse on follow-ups. `current_user` (roadmap
    Sprint 9) supplies both the audit log's user_id and the groups
    ChatService forwards to SearchService for ACL trimming.

    `current_user` is a `Depends()` parameter, so FastAPI resolves it (and
    raises 401 on a missing/invalid token) before this function body ever
    runs — i.e. before `chat_service.handle_message()` is even called and
    long before any SSE bytes are written, satisfying the "auth before the
    stream opens" requirement (roadmap §7 risk) without any extra ordering
    logic here."""
    session_id = request.session_id or str(uuid4())
    result = await chat_service.handle_message(
        session_id=session_id,
        user_id=current_user.user_id,
        groups=current_user.groups,
        message=request.message,
    )
    return StreamingResponse(
        _stream_answer(result),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _stream_answer(result: ChatAnswer) -> AsyncIterator[str]:
    for start in range(0, len(result.answer), _STREAM_CHUNK_CHARS):
        chunk = result.answer[start : start + _STREAM_CHUNK_CHARS]
        yield _sse_event("token", {"token": chunk})
    yield _sse_event(
        "citations",
        {
            "citations": [
                _to_citation_response(citation).model_dump() for citation in result.citations
            ],
            "session_id": result.session_id,
        },
    )


def _sse_event(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.get("/sessions", response_model=list[ChatSessionResponse])
async def list_sessions(
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> list[ChatSessionResponse]:
    """The calling user's own conversations, most recently active first
    (roadmap §7) — never another user's, since ChatHistoryRepository.
    list_sessions() is always scoped to current_user.user_id."""
    sessions = await container.chat_history.list_sessions(current_user.user_id)
    return [
        ChatSessionResponse(
            id=session.id,
            title=session.title,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )
        for session in sessions
    ]


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageResponse])
async def get_session_messages(
    session_id: str,
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
    limit: Annotated[int, Query(gt=0, le=_MAX_MESSAGES_LIMIT)] = _DEFAULT_MESSAGES_LIMIT,
) -> list[ChatMessageResponse]:
    """Full turn-by-turn history for one of the calling user's own
    sessions, oldest first. Ownership is checked against `list_sessions()`
    (ChatMessage/chat_messages carries no user_id of its own — see roadmap
    §6) rather than trusting the path parameter; a session_id that exists
    but belongs to someone else 404s, the same as one that doesn't exist at
    all, so this never confirms another user's session id to a caller who
    doesn't own it."""
    owned_session_ids = {
        session.id for session in await container.chat_history.list_sessions(current_user.user_id)
    }
    if session_id not in owned_session_ids:
        raise ConversationNotFoundError()

    messages = await container.chat_history.get_recent(session_id, limit=limit)
    return [
        ChatMessageResponse(
            id=message.id,
            role=message.role,
            content=message.content,
            citations=[_to_citation_response(citation) for citation in message.citations],
            created_at=message.created_at,
        )
        for message in messages
    ]


def _to_citation_response(citation: Citation) -> CitationResponse:
    return CitationResponse(
        document_id=citation.document_id,
        filename=citation.document_name,
        page_number=citation.page,
        section_heading=citation.section,
    )
