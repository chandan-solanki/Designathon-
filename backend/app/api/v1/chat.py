from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import get_chat_service
from app.core.security import get_current_user
from app.domain.models.citation import Citation
from app.domain.models.user import UserContext
from app.domain.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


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

    message: str = Field(min_length=1)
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


class ChatResponse(BaseModel):
    answer: str
    citations: list[CitationResponse]
    session_id: str


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    chat_service: Annotated[ChatService, Depends(get_chat_service)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> ChatResponse:
    """Question -> SearchService -> PromptBuilder -> LLMService -> grounded
    answer + citations (see Sprint 7 roadmap). Conversation-history
    persistence and audit logging happen inside ChatService. `session_id`
    is optional on the first message of a conversation — a fresh one is
    minted here and returned in the response for the caller to reuse on
    follow-ups. `current_user` (roadmap Sprint 9) supplies both the audit
    log's user_id and the groups ChatService forwards to SearchService for
    ACL trimming — ChatService itself never validates the token."""
    session_id = request.session_id or str(uuid4())
    result = await chat_service.handle_message(
        session_id=session_id,
        user_id=current_user.user_id,
        groups=current_user.groups,
        message=request.message,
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
