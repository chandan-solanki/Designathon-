from collections.abc import AsyncIterator
from datetime import UTC, datetime

import tiktoken

from app.domain.interfaces.audit_log_repository import AuditLogRepository
from app.domain.interfaces.chat_history_repository import ChatHistoryRepository
from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.llm_service import LLMService
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.domain.models.chat import AuditEntry, ChatMessage, ChatSession, Message, MessageRole
from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.search_result import SearchResult, SecurityFilter
from app.domain.services.chat_service import ChatService
from app.domain.services.prompt_builder import NO_ANSWER_RESPONSE, PromptBuilder
from app.domain.services.search_service import SearchService
from tests.support.fake_document_metadata_repository import FakeDocumentMetadataRepository

_encoding = tiktoken.get_encoding("cl100k_base")


class FakeEmbeddingService(EmbeddingService):
    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0] for _ in texts]


class FakeVectorSearchService(VectorSearchService):
    def __init__(self, results: list[SearchResult]) -> None:
        self._results = results

    async def index(self, chunks: list[EmbeddedChunk]) -> None:
        raise NotImplementedError

    async def search(
        self, query_embedding: list[float], acl_filter: SecurityFilter, top_k: int
    ) -> list[SearchResult]:
        return self._results

    async def delete_by_document(self, document_id: str) -> None:
        raise NotImplementedError


class FakeLLMService(LLMService):
    def __init__(self, response: str = "Remote work is allowed up to 3 days a week [1].") -> None:
        self.response = response
        self.calls: list[list[Message]] = []

    async def complete(self, messages: list[Message]) -> str:
        self.calls.append(messages)
        return self.response

    async def stream_complete(self, messages: list[Message]) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover - makes this an async generator to match the ABC


class FakeChatHistoryRepository(ChatHistoryRepository):
    def __init__(self, seed: list[ChatMessage] | None = None) -> None:
        self.saved: list[ChatMessage] = list(seed or [])

    async def get_recent(self, session_id: str, limit: int) -> list[ChatMessage]:
        matching = sorted(
            (m for m in self.saved if m.session_id == session_id), key=lambda m: m.created_at
        )
        return matching[-limit:]

    async def save(self, message: ChatMessage) -> None:
        self.saved.append(message)

    async def list_sessions(self, user_id: str) -> list[ChatSession]:
        raise NotImplementedError


class FakeAuditLogRepository(AuditLogRepository):
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    async def append(self, entry: AuditEntry) -> None:
        self.entries.append(entry)

    async def list(self, user_id: str | None = None, limit: int = 100) -> list[AuditEntry]:
        return self.entries


def _result(chunk_id: str = "c1", score: float = 0.9) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        document_name="policy.pdf",
        text="Remote work is allowed up to 3 days a week.",
        score=score,
        page=2,
        section="Remote Work",
    )


def _search_service(results: list[SearchResult]) -> SearchService:
    return SearchService(
        embedding=FakeEmbeddingService(),
        vector_search=FakeVectorSearchService(results),
        doc_metadata=FakeDocumentMetadataRepository(),
        default_top_k=5,
        no_match_threshold=0.35,
    )


def _chat_message(
    *, session_id: str, role: MessageRole, content: str, created_at: datetime
) -> ChatMessage:
    return ChatMessage(
        id=f"msg-{content[:8]}",
        session_id=session_id,
        role=role,
        content=content,
        citations=[],
        created_at=created_at,
    )


def _service(
    *,
    results: list[SearchResult] | None = None,
    llm: FakeLLMService | None = None,
    chat_history: FakeChatHistoryRepository | None = None,
    audit_log: FakeAuditLogRepository | None = None,
    history_max_turns: int = 10,
    history_token_budget: int = 2000,
) -> tuple[ChatService, FakeLLMService, FakeChatHistoryRepository, FakeAuditLogRepository]:
    llm = llm or FakeLLMService()
    chat_history = chat_history or FakeChatHistoryRepository()
    audit_log = audit_log or FakeAuditLogRepository()
    service = ChatService(
        search=_search_service(results if results is not None else [_result()]),
        llm=llm,
        chat_history=chat_history,
        audit_log=audit_log,
        prompt_builder=PromptBuilder(),
        history_max_turns=history_max_turns,
        history_token_budget=history_token_budget,
    )
    return service, llm, chat_history, audit_log


async def test_handle_message_returns_grounded_answer_and_citations() -> None:
    service, llm, _, _ = _service(results=[_result("c1")])

    result = await service.handle_message(
        session_id="session-1", user_id="alice", message="what is the remote work policy?"
    )

    assert result.answer == llm.response
    assert result.session_id == "session-1"
    assert [c.document_id for c in result.citations] == ["doc-c1"]
    assert result.citations[0].number == 1


async def test_handle_message_calls_llm_with_a_prompt_built_from_retrieved_chunks() -> None:
    service, llm, _, _ = _service(results=[_result("c1")])

    await service.handle_message(session_id="s1", user_id="alice", message="what is the policy?")

    [sent_messages] = llm.calls
    assert sent_messages[0].role == MessageRole.SYSTEM
    assert "Remote work is allowed up to 3 days a week." in sent_messages[0].content
    assert sent_messages[-1] == Message(role=MessageRole.USER, content="what is the policy?")


async def test_handle_message_skips_llm_and_returns_fallback_when_no_chunks_retrieved() -> None:
    service, llm, _, _ = _service(results=[])

    result = await service.handle_message(session_id="s1", user_id="alice", message="anything?")

    assert result.answer == NO_ANSWER_RESPONSE
    assert result.citations == []
    assert llm.calls == []


async def test_handle_message_persists_user_and_assistant_turns() -> None:
    service, llm, chat_history, _ = _service(results=[_result("c1")])

    await service.handle_message(session_id="s1", user_id="alice", message="what is the policy?")

    assert len(chat_history.saved) == 2
    user_turn, assistant_turn = chat_history.saved
    assert user_turn.role == MessageRole.USER
    assert user_turn.content == "what is the policy?"
    assert user_turn.citations == []
    assert assistant_turn.role == MessageRole.ASSISTANT
    assert assistant_turn.content == llm.response
    assert [c.document_id for c in assistant_turn.citations] == ["doc-c1"]


async def test_handle_message_persists_history_even_on_no_match() -> None:
    service, _, chat_history, _ = _service(results=[])

    await service.handle_message(session_id="s1", user_id="alice", message="anything?")

    assert len(chat_history.saved) == 2
    assert chat_history.saved[1].content == NO_ANSWER_RESPONSE
    assert chat_history.saved[1].citations == []


async def test_handle_message_records_audit_log_entry() -> None:
    service, llm, _, audit_log = _service(results=[_result("c1")])

    result = await service.handle_message(
        session_id="session-42", user_id="alice", message="what is the policy?"
    )

    [entry] = audit_log.entries
    assert entry.action == "chat.query"
    assert entry.user_id == "alice"
    assert entry.resource_id == "session-42"
    assert entry.query == "what is the policy?"
    assert entry.retrieved_chunk_ids == ["c1"]
    assert entry.answer_snippet == result.answer[:200]
    assert entry.detail == f"answer_length={len(result.answer)}"
    assert entry.latency_ms is not None
    assert entry.latency_ms >= 0


async def test_handle_message_records_audit_log_entry_on_no_match() -> None:
    service, _, _, audit_log = _service(results=[])

    await service.handle_message(session_id="s1", user_id="alice", message="anything?")

    [entry] = audit_log.entries
    assert entry.retrieved_chunk_ids == []
    assert entry.answer_snippet == NO_ANSWER_RESPONSE


async def test_handle_message_includes_prior_turns_from_chat_history() -> None:
    base = datetime(2026, 1, 1, tzinfo=UTC)
    seed = [
        _chat_message(
            session_id="s1",
            role=MessageRole.USER,
            content="what is the vacation policy?",
            created_at=base,
        ),
        _chat_message(
            session_id="s1",
            role=MessageRole.ASSISTANT,
            content="Employees get 20 days per year.",
            created_at=base,
        ),
    ]
    service, llm, _, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(session_id="s1", user_id="alice", message="what about sick days?")

    [sent_messages] = llm.calls
    history_contents = [m.content for m in sent_messages]
    assert "what is the vacation policy?" in history_contents
    assert "Employees get 20 days per year." in history_contents


async def test_handle_message_only_loads_history_for_the_given_session() -> None:
    base = datetime(2026, 1, 1, tzinfo=UTC)
    seed = [
        _chat_message(
            session_id="other-session",
            role=MessageRole.USER,
            content="unrelated turn",
            created_at=base,
        )
    ]
    service, llm, _, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(session_id="s1", user_id="alice", message="a question")

    [sent_messages] = llm.calls
    assert "unrelated turn" not in [m.content for m in sent_messages]


async def test_handle_message_respects_history_max_turns() -> None:
    base = datetime(2026, 1, 1, tzinfo=UTC)
    seed = [
        _chat_message(
            session_id="s1", role=MessageRole.USER, content=f"turn number {i}", created_at=base
        )
        for i in range(5)
    ]
    service, llm, _, _ = _service(
        results=[_result("c1")],
        chat_history=FakeChatHistoryRepository(seed=seed),
        history_max_turns=2,
        history_token_budget=100_000,
    )

    await service.handle_message(session_id="s1", user_id="alice", message="latest question")

    [sent_messages] = llm.calls
    history_contents = [m.content for m in sent_messages if m.content.startswith("turn number")]
    assert history_contents == ["turn number 3", "turn number 4"]


async def test_handle_message_trims_oldest_history_first_at_token_budget_boundary() -> None:
    older = "this is the older turn from earlier in the conversation"
    recent = "this is the most recent turn right before the follow-up"
    recent_tokens = len(_encoding.encode(recent))
    base = datetime(2026, 1, 1, tzinfo=UTC)
    seed = [
        _chat_message(session_id="s1", role=MessageRole.USER, content=older, created_at=base),
        _chat_message(
            session_id="s1",
            role=MessageRole.ASSISTANT,
            content=recent,
            created_at=datetime(2026, 1, 2, tzinfo=UTC),
        ),
    ]
    service, llm, _, _ = _service(
        results=[_result("c1")],
        chat_history=FakeChatHistoryRepository(seed=seed),
        history_max_turns=10,
        history_token_budget=recent_tokens,
    )

    await service.handle_message(session_id="s1", user_id="alice", message="follow-up")

    [sent_messages] = llm.calls
    history_contents = [m.content for m in sent_messages if m.content in {older, recent}]
    assert history_contents == [recent]


async def test_handle_message_with_zero_token_budget_drops_all_history() -> None:
    base = datetime(2026, 1, 1, tzinfo=UTC)
    seed = [
        _chat_message(
            session_id="s1", role=MessageRole.USER, content="some prior turn", created_at=base
        )
    ]
    service, llm, _, _ = _service(
        results=[_result("c1")],
        chat_history=FakeChatHistoryRepository(seed=seed),
        history_token_budget=0,
    )

    await service.handle_message(session_id="s1", user_id="alice", message="question")

    [sent_messages] = llm.calls
    assert "some prior turn" not in [m.content for m in sent_messages]
