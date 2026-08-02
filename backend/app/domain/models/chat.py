from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.domain.models.citation import Citation


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class Message(BaseModel):
    """A single prompt message passed to LLMService.complete()/stream_complete()."""

    role: MessageRole
    content: str


class ChatSession(BaseModel):
    id: str
    user_id: str
    title: str | None = None
    created_at: datetime
    updated_at: datetime


class ChatMessage(BaseModel):
    id: str
    session_id: str
    role: MessageRole
    content: str
    citations: list[Citation] = Field(default_factory=list)
    created_at: datetime


class ChatAnswer(BaseModel):
    """Return shape of ChatService.handle_message() (Sprint 7) — the API
    layer maps this directly onto the POST /api/v1/chat response schema."""

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    session_id: str


class AuditEntry(BaseModel):
    """A generic audit record. `action` names the event (e.g.
    "document.upload", "document.delete", "document.reindex" — Sprint 5;
    "search.query" — Sprint 6; "chat.query" — Sprint 7). The chat/search
    query fields below are only populated for those actions; `resource_id`/
    `detail` cover everything else (see roadmap §6, extended in Sprint 5 since the
    original schema was chat-query-shaped only)."""

    id: str
    user_id: str
    action: str
    timestamp: datetime
    resource_id: str | None = None
    detail: str | None = None
    query: str | None = None
    rewritten_query: str | None = None
    retrieved_chunk_ids: list[str] = Field(default_factory=list)
    answer_snippet: str | None = None
    latency_ms: float | None = None
