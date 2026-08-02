from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_chat_service
from app.domain.models.citation import Citation
from app.domain.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])

# Sprint 7 has no identity provider wired (Sprint 9) — every request acts as
# this single local-dev user until auth lands, same convention as
# documents.py/search.py.
_LOCAL_DEV_USER_ID = "local-dev-user"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    session_id: str | None = None


class CitationResponse(BaseModel):
    document_id: str
    filename: str
    page_number: int | None = None
    section_heading: str | None = None


class ChatResponse(BaseModel):
    answer: str
    citations: list[CitationResponse]
    session_id: str


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    chat_service: Annotated[ChatService, Depends(get_chat_service)],
) -> ChatResponse:
    """Question -> SearchService -> PromptBuilder -> LLMService -> grounded
    answer + citations (see Sprint 7 roadmap). Conversation-history
    persistence and audit logging happen inside ChatService. `session_id`
    is optional on the first message of a conversation — a fresh one is
    minted here and returned in the response for the caller to reuse on
    follow-ups."""
    session_id = request.session_id or str(uuid4())
    result = await chat_service.handle_message(
        session_id=session_id, user_id=_LOCAL_DEV_USER_ID, message=request.message
    )
    return ChatResponse(
        answer=result.answer,
        citations=[_to_citation_response(citation) for citation in result.citations],
        session_id=result.session_id,
    )


def _to_citation_response(citation: Citation) -> CitationResponse:
    return CitationResponse(
        document_id=citation.document_id,
        filename=citation.document_name,
        page_number=citation.page,
        section_heading=citation.section,
    )
