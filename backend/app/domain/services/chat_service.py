import time
from datetime import UTC, datetime
from uuid import uuid4

import tiktoken

from app.domain.interfaces.audit_log_repository import AuditLogRepository
from app.domain.interfaces.chat_history_repository import ChatHistoryRepository
from app.domain.interfaces.llm_service import LLMService
from app.domain.models.chat import AuditEntry, ChatAnswer, ChatMessage, MessageRole
from app.domain.models.citation import Citation
from app.domain.services.citation_builder import build_citations
from app.domain.services.prompt_builder import NO_ANSWER_RESPONSE, PromptBuilder
from app.domain.services.search_service import SearchService

_ENCODING_NAME = "cl100k_base"
_ANSWER_SNIPPET_LENGTH = 200


class ChatService:
    """Orchestrates one full RAG chat turn (see Sprint 7 roadmap):

        Question -> SearchService -> [no chunks -> fixed fallback]
                                   -> PromptBuilder -> LLMService -> answer
                                   -> citations -> persisted history
                                   -> audit log -> ChatAnswer

    Depends only on interfaces (SearchService, LLMService,
    ChatHistoryRepository, AuditLogRepository) plus PromptBuilder — a pure,
    provider-agnostic collaborator, the same pattern IngestionService uses
    for ChunkingService. Never references Ollama, OpenAI, or Azure by name.
    """

    def __init__(
        self,
        search: SearchService,
        llm: LLMService,
        chat_history: ChatHistoryRepository,
        audit_log: AuditLogRepository,
        prompt_builder: PromptBuilder,
        history_max_turns: int,
        history_token_budget: int,
    ) -> None:
        self._search = search
        self._llm = llm
        self._chat_history = chat_history
        self._audit_log = audit_log
        self._prompt_builder = prompt_builder
        self._history_max_turns = history_max_turns
        self._history_token_budget = history_token_budget
        self._encoding = tiktoken.get_encoding(_ENCODING_NAME)

    async def handle_message(self, *, session_id: str, user_id: str, message: str) -> ChatAnswer:
        started = time.monotonic()
        chunks = await self._search.search(message)

        if not chunks:
            # No-match: per roadmap §11/Sprint 7 §8, the LLM is never called
            # when retrieval found nothing — the fixed fallback is the only
            # possible answer, so there is nothing for the model to add and
            # nothing it could contribute except a hallucination risk.
            answer = NO_ANSWER_RESPONSE
            citations: list[Citation] = []
        else:
            history = await self._load_trimmed_history(session_id)
            prompt = self._prompt_builder.build(question=message, chunks=chunks, history=history)
            answer = await self._llm.complete(prompt)
            citations = build_citations(chunks)

        await self._persist_turn(
            session_id=session_id, question=message, answer=answer, citations=citations
        )

        latency_ms = (time.monotonic() - started) * 1000
        await self._audit_log.append(
            AuditEntry(
                id=str(uuid4()),
                user_id=user_id,
                action="chat.query",
                timestamp=datetime.now(UTC),
                resource_id=session_id,
                detail=f"answer_length={len(answer)}",
                query=message,
                retrieved_chunk_ids=[chunk.chunk_id for chunk in chunks],
                answer_snippet=answer[:_ANSWER_SNIPPET_LENGTH],
                latency_ms=latency_ms,
            )
        )

        return ChatAnswer(answer=answer, citations=citations, session_id=session_id)

    async def _load_trimmed_history(self, session_id: str) -> list[ChatMessage]:
        recent = await self._chat_history.get_recent(session_id, limit=self._history_max_turns)
        return self._trim_to_token_budget(recent)

    def _trim_to_token_budget(self, messages: list[ChatMessage]) -> list[ChatMessage]:
        """Drops oldest-first until the running token count fits
        HISTORY_TOKEN_BUDGET (roadmap §16) — applied on top of the
        HISTORY_MAX_TURNS cap already enforced by the get_recent() limit."""
        token_counts = [len(self._encoding.encode(message.content)) for message in messages]
        total = sum(token_counts)
        start = 0
        while total > self._history_token_budget and start < len(messages):
            total -= token_counts[start]
            start += 1
        return messages[start:]

    async def _persist_turn(
        self, *, session_id: str, question: str, answer: str, citations: list[Citation]
    ) -> None:
        await self._chat_history.save(
            ChatMessage(
                id=str(uuid4()),
                session_id=session_id,
                role=MessageRole.USER,
                content=question,
                citations=[],
                created_at=datetime.now(UTC),
            )
        )
        await self._chat_history.save(
            ChatMessage(
                id=str(uuid4()),
                session_id=session_id,
                role=MessageRole.ASSISTANT,
                content=answer,
                citations=citations,
                created_at=datetime.now(UTC),
            )
        )
