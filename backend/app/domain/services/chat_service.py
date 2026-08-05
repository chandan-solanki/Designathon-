import logging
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
_TITLE_MAX_LENGTH = 60

logger = logging.getLogger(__name__)


class ChatService:
    """Orchestrates one full RAG chat turn (see Sprint 7/8 roadmap):

        Question -> load + trim history
                  -> [history exists -> rewrite into a standalone query
                      | else -> keep the original question]
                  -> SearchService(rewritten query) -> [no chunks -> fixed fallback]
                  -> PromptBuilder(original question, chunks, history) -> LLMService -> answer
                  -> citations -> persisted history (original question, not rewritten)
                  -> audit log (original + rewritten query) -> ChatAnswer

    Only retrieval ever sees the rewritten query — conversation history,
    the final answer prompt, and the response persist/reflect exactly what
    the user typed (see Sprint 8 roadmap §3). A failed or empty rewrite
    falls back to the original question rather than failing the turn.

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

    async def handle_message(
        self, *, session_id: str, user_id: str, groups: list[str], message: str
    ) -> ChatAnswer:
        started = time.monotonic()

        # `title` is only ever applied on a session's first turn (see
        # ChatHistoryRepository.ensure_session) — passing it on every turn
        # is harmless, since later calls just ignore it.
        await self._chat_history.ensure_session(session_id, user_id, title=_derive_title(message))

        history = await self._load_trimmed_history(session_id)
        rewritten_query = (
            await self._rewrite_query(history=history, latest_message=message)
            if history
            else message
        )

        chunks = await self._search.search(rewritten_query, groups=groups)

        if not chunks:
            # No-match: per roadmap §11/Sprint 7 §8, the LLM is never called
            # when retrieval found nothing — the fixed fallback is the only
            # possible answer, so there is nothing for the model to add and
            # nothing it could contribute except a hallucination risk.
            answer = NO_ANSWER_RESPONSE
            citations: list[Citation] = []
        else:
            # The original `message`, not `rewritten_query`, goes into the
            # answer prompt (Sprint 8 roadmap §3: "only retrieval should
            # use the rewritten query") — the model already sees full
            # history for context, and should respond to what the user
            # actually typed.
            prompt = self._prompt_builder.build(question=message, chunks=chunks, history=history)
            answer = await self._llm.complete(prompt)
            citations = build_citations(chunks, answer)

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
                rewritten_query=rewritten_query,
                retrieved_chunk_ids=[chunk.chunk_id for chunk in chunks],
                answer_snippet=answer[:_ANSWER_SNIPPET_LENGTH],
                latency_ms=latency_ms,
            )
        )

        logger.info(
            "Chat turn completed",
            extra={
                "session_id": session_id,
                "user_id": user_id,
                "chunk_count": len(chunks),
                "citation_count": len(citations),
                "latency_ms": round(latency_ms, 2),
            },
        )

        return ChatAnswer(answer=answer, citations=citations, session_id=session_id)

    async def _rewrite_query(self, *, history: list[ChatMessage], latest_message: str) -> str:
        """Rewrites `latest_message` into a standalone query for retrieval
        only (see Sprint 8 roadmap §1). Query rewriting is a best-effort
        optimization, not a hard dependency of the chat turn: any failure —
        timeout, connection error, malformed response, or an empty/blank
        result — falls back to the original message rather than failing
        the whole request. LLMService is provider-agnostic, so the
        exception types a real provider can raise aren't enumerable here;
        catching broadly is the correct provider-agnostic degrade-gracefully
        behavior, not a masked bug.
        """
        prompt = self._prompt_builder.build_rewrite_prompt(
            history=history, latest_message=latest_message
        )
        try:
            rewritten = await self._llm.complete(prompt)
        except Exception as exc:  # broad on purpose - see docstring
            logger.warning(
                "Query rewrite failed, falling back to the original message: %s", exc
            )
            return latest_message
        cleaned = rewritten.strip()
        return cleaned if cleaned else latest_message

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


def _derive_title(message: str) -> str:
    """A session's title is its opening message, trimmed to something a
    session-list UI can render on one line — never the rewritten query
    (session titling, like conversation history, reflects what the user
    actually typed)."""
    stripped = message.strip()
    if len(stripped) <= _TITLE_MAX_LENGTH:
        return stripped
    return stripped[: _TITLE_MAX_LENGTH - 1].rstrip() + "…"
