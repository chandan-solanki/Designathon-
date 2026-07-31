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


class AuditEntry(BaseModel):
    id: str
    user_id: str
    query: str
    rewritten_query: str
    retrieved_chunk_ids: list[str]
    answer_snippet: str
    latency_ms: float
    timestamp: datetime
