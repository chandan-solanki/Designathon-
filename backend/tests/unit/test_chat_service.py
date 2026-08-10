import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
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

_encoding = tiktoken.get_encoding("cl100k_base")

_DEFAULT_ANSWER = "Remote work is allowed up to 3 days a week [1]."
_DEFAULT_REWRITE = "What does the remote work policy say about managers?"


class FakeEmbeddingService(EmbeddingService):
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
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


def _is_rewrite_prompt(messages: list[Message]) -> bool:
    """PromptBuilder's rewrite prompt and answer prompt are both plain
    `list[Message]` — the only way a fake LLM can tell them apart (short of
    depending on PromptBuilder internals) is the distinct system-prompt
    wording, same as a real provider-agnostic LLMService would receive."""
    return "standalone" in messages[0].content.lower()


class FakeLLMService(LLMService):
    def __init__(
        self,
        answer: str = _DEFAULT_ANSWER,
        rewritten_query: str = _DEFAULT_REWRITE,
        fail_rewrite: bool = False,
    ) -> None:
        self.answer = answer
        self.rewritten_query = rewritten_query
        self.fail_rewrite = fail_rewrite
        self.calls: list[list[Message]] = []

    async def complete(self, messages: list[Message]) -> str:
        self.calls.append(messages)
        if _is_rewrite_prompt(messages):
            if self.fail_rewrite:
                raise RuntimeError("Ollama server unavailable")
            return self.rewritten_query
        return self.answer

    async def stream_complete(self, messages: list[Message]) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover - makes this an async generator to match the ABC


class FakeChatHistoryRepository(ChatHistoryRepository):
    def __init__(self, seed: list[ChatMessage] | None = None) -> None:
        self.saved: list[ChatMessage] = list(seed or [])
        self.ensured_sessions: list[tuple[str, str, str | None]] = []

    async def get_recent(self, session_id: str, limit: int) -> list[ChatMessage]:
        matching = sorted(
            (m for m in self.saved if m.session_id == session_id), key=lambda m: m.created_at
        )
        return matching[-limit:]

    async def save(self, message: ChatMessage) -> None:
        self.saved.append(message)

    async def list_sessions(self, user_id: str) -> list[ChatSession]:
        raise NotImplementedError

    async def ensure_session(self, session_id: str, user_id: str, title: str | None = None) -> None:
        self.ensured_sessions.append((session_id, user_id, title))


class FakeAuditLogRepository(AuditLogRepository):
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    async def append(self, entry: AuditEntry) -> None:
        self.entries.append(entry)

    async def list(
        self, user_id: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[AuditEntry]:
        return self.entries

    async def count(self, user_id: str | None = None) -> int:
        return len(self.entries)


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


def _search_service(results: list[SearchResult], embedding: FakeEmbeddingService) -> SearchService:
    return SearchService(
        embedding=embedding,
        vector_search=FakeVectorSearchService(results),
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
    embedding: FakeEmbeddingService | None = None,
    history_max_turns: int = 10,
    history_token_budget: int = 2000,
) -> tuple[
    ChatService,
    FakeLLMService,
    FakeChatHistoryRepository,
    FakeAuditLogRepository,
    FakeEmbeddingService,
]:
    llm = llm or FakeLLMService()
    chat_history = chat_history or FakeChatHistoryRepository()
    audit_log = audit_log or FakeAuditLogRepository()
    embedding = embedding or FakeEmbeddingService()
    service = ChatService(
        search=_search_service(results if results is not None else [_result()], embedding),
        llm=llm,
        chat_history=chat_history,
        audit_log=audit_log,
        prompt_builder=PromptBuilder(),
        history_max_turns=history_max_turns,
        history_token_budget=history_token_budget,
    )
    return service, llm, chat_history, audit_log, embedding


async def test_handle_message_returns_grounded_answer_and_citations() -> None:
    service, llm, _, _, _ = _service(results=[_result("c1")])

    result = await service.handle_message(
        session_id="session-1",
        user_id="alice",
        groups=["AllEmployees"],
        message="what is the remote work policy?",
    )

    assert result.answer == llm.answer
    assert result.session_id == "session-1"
    assert [c.document_id for c in result.citations] == ["doc-c1"]
    assert result.citations[0].number == 1


async def test_handle_message_calls_llm_with_a_prompt_built_from_retrieved_chunks() -> None:
    service, llm, _, _, _ = _service(results=[_result("c1")])

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="what is the policy?"
    )

    [sent_messages] = llm.calls
    assert sent_messages[0].role == MessageRole.SYSTEM
    assert "Remote work is allowed up to 3 days a week." in sent_messages[0].content
    assert sent_messages[-1] == Message(role=MessageRole.USER, content="what is the policy?")


async def test_handle_message_skips_llm_and_returns_fallback_when_no_chunks_retrieved() -> None:
    service, llm, _, _, _ = _service(results=[])

    result = await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="anything?"
    )

    assert result.answer == NO_ANSWER_RESPONSE
    assert result.citations == []
    assert llm.calls == []


async def test_handle_message_persists_user_and_assistant_turns() -> None:
    service, llm, chat_history, _, _ = _service(results=[_result("c1")])

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="what is the policy?"
    )

    assert len(chat_history.saved) == 2
    user_turn, assistant_turn = chat_history.saved
    assert user_turn.role == MessageRole.USER
    assert user_turn.content == "what is the policy?"
    assert user_turn.citations == []
    assert assistant_turn.role == MessageRole.ASSISTANT
    assert assistant_turn.content == llm.answer
    assert [c.document_id for c in assistant_turn.citations] == ["doc-c1"]


async def test_handle_message_ensures_the_session_exists_for_the_calling_user() -> None:
    service, _, chat_history, _, _ = _service(results=[_result("c1")])

    await service.handle_message(
        session_id="session-42", user_id="alice", groups=["AllEmployees"], message="hi"
    )

    assert chat_history.ensured_sessions == [("session-42", "alice", "hi")]


async def test_handle_message_derives_session_title_from_the_original_message() -> None:
    service, _, chat_history, _, _ = _service(results=[_result("c1")])

    await service.handle_message(
        session_id="s1",
        user_id="alice",
        groups=["AllEmployees"],
        message="  what is the remote work policy?  ",
    )

    [(_, _, title)] = chat_history.ensured_sessions
    assert title == "what is the remote work policy?"


async def test_handle_message_truncates_a_long_message_into_the_session_title() -> None:
    service, _, chat_history, _, _ = _service(results=[_result("c1")])
    long_message = "x" * 100

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message=long_message
    )

    [(_, _, title)] = chat_history.ensured_sessions
    assert title is not None
    assert len(title) == 60
    assert title.endswith("…")
    assert title.startswith("x" * 59)


async def test_handle_message_uses_original_message_for_title_not_rewritten_query() -> None:
    seed = _seed_remote_work_history()
    service, llm, chat_history, _, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="What about managers?"
    )

    # ensured_sessions isn't seeded (unlike `saved`) — one handle_message()
    # call means exactly one ensure_session() call.
    [(_, _, title)] = chat_history.ensured_sessions
    assert title == "What about managers?"
    assert title != llm.rewritten_query


async def test_handle_message_persists_history_even_on_no_match() -> None:
    service, _, chat_history, _, _ = _service(results=[])

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="anything?"
    )

    assert len(chat_history.saved) == 2
    assert chat_history.saved[1].content == NO_ANSWER_RESPONSE
    assert chat_history.saved[1].citations == []


async def test_handle_message_records_audit_log_entry() -> None:
    service, llm, _, audit_log, _ = _service(results=[_result("c1")])

    result = await service.handle_message(
        session_id="session-42",
        user_id="alice",
        groups=["AllEmployees"],
        message="what is the policy?",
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


async def test_handle_message_audit_log_rewritten_query_equals_original_when_no_history() -> None:
    service, _, _, audit_log, _ = _service(results=[_result("c1")])

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="what is the policy?"
    )

    [entry] = audit_log.entries
    assert entry.query == "what is the policy?"
    assert entry.rewritten_query == "what is the policy?"


async def test_handle_message_records_audit_log_entry_on_no_match() -> None:
    service, _, _, audit_log, _ = _service(results=[])

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="anything?"
    )

    [entry] = audit_log.entries
    assert entry.retrieved_chunk_ids == []
    assert entry.answer_snippet == NO_ANSWER_RESPONSE
    assert entry.rewritten_query == "anything?"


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
    service, llm, _, _, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="what about sick days?"
    )

    answer_prompt = llm.calls[-1]
    history_contents = [m.content for m in answer_prompt]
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
    service, llm, _, _, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="a question"
    )

    # No history for *this* session -> no rewrite attempted -> exactly one
    # LLM call (answer generation only).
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
    service, llm, _, _, _ = _service(
        results=[_result("c1")],
        chat_history=FakeChatHistoryRepository(seed=seed),
        history_max_turns=2,
        history_token_budget=100_000,
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="latest question"
    )

    answer_prompt = llm.calls[-1]
    history_contents = [m.content for m in answer_prompt if m.content.startswith("turn number")]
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
    service, llm, _, _, _ = _service(
        results=[_result("c1")],
        chat_history=FakeChatHistoryRepository(seed=seed),
        history_max_turns=10,
        history_token_budget=recent_tokens,
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="follow-up"
    )

    answer_prompt = llm.calls[-1]
    history_contents = [m.content for m in answer_prompt if m.content in {older, recent}]
    assert history_contents == [recent]


async def test_handle_message_with_zero_token_budget_drops_all_history() -> None:
    base = datetime(2026, 1, 1, tzinfo=UTC)
    seed = [
        _chat_message(
            session_id="s1", role=MessageRole.USER, content="some prior turn", created_at=base
        )
    ]
    service, llm, _, _, _ = _service(
        results=[_result("c1")],
        chat_history=FakeChatHistoryRepository(seed=seed),
        history_token_budget=0,
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="question"
    )

    # Trimming drops the only seeded turn -> post-trim history is empty ->
    # no rewrite attempted -> exactly one LLM call (answer generation only).
    [sent_messages] = llm.calls
    assert "some prior turn" not in [m.content for m in sent_messages]


# --- Sprint 8: query rewrite -------------------------------------------------


def _seed_remote_work_history(session_id: str = "s1") -> list[ChatMessage]:
    base = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        _chat_message(
            session_id=session_id,
            role=MessageRole.USER,
            content="Explain the remote work policy.",
            created_at=base,
        ),
        _chat_message(
            session_id=session_id,
            role=MessageRole.ASSISTANT,
            content="Employees may work remotely up to 3 days a week.",
            created_at=base,
        ),
    ]


async def test_handle_message_with_no_history_does_not_rewrite_and_searches_with_original() -> None:
    service, llm, _, _, embedding = _service(results=[_result("c1")])

    await service.handle_message(
        session_id="s1",
        user_id="alice",
        groups=["AllEmployees"],
        message="what is the remote work policy?",
    )

    # Exactly one LLM call (answer generation) — no rewrite call made.
    assert len(llm.calls) == 1
    assert not _is_rewrite_prompt(llm.calls[0])
    assert embedding.calls[-1] == ["what is the remote work policy?"]


async def test_handle_message_with_prior_history_rewrites_query_before_search() -> None:
    seed = _seed_remote_work_history()
    service, llm, _, _, embedding = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="What about managers?"
    )

    # Two LLM calls: rewrite, then answer generation.
    assert len(llm.calls) == 2
    assert _is_rewrite_prompt(llm.calls[0])
    assert not _is_rewrite_prompt(llm.calls[1])
    # SearchService (and therefore the embedding call feeding it) received
    # the rewritten query, not the raw follow-up.
    assert embedding.calls[-1] == [llm.rewritten_query]


async def test_handle_message_rewrite_prompt_includes_history_and_latest_message() -> None:
    seed = _seed_remote_work_history()
    service, llm, _, _, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="What about managers?"
    )

    rewrite_prompt = llm.calls[0]
    contents = [m.content for m in rewrite_prompt]
    assert "Explain the remote work policy." in contents
    assert "Employees may work remotely up to 3 days a week." in contents
    assert rewrite_prompt[-1] == Message(role=MessageRole.USER, content="What about managers?")


async def test_handle_message_persists_original_message_not_rewritten_query() -> None:
    seed = _seed_remote_work_history()
    service, llm, chat_history, _, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="What about managers?"
    )

    new_turns = chat_history.saved[len(seed) :]
    user_turn, _assistant_turn = new_turns
    assert user_turn.content == "What about managers?"
    assert user_turn.content != llm.rewritten_query


async def test_handle_message_final_answer_prompt_uses_original_question_not_rewritten() -> None:
    seed = _seed_remote_work_history()
    service, llm, _, _, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="What about managers?"
    )

    answer_prompt = llm.calls[-1]
    assert answer_prompt[-1] == Message(role=MessageRole.USER, content="What about managers?")


async def test_handle_message_records_rewritten_query_in_audit_log() -> None:
    seed = _seed_remote_work_history()
    service, llm, _, audit_log, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="What about managers?"
    )

    [entry] = audit_log.entries
    assert entry.query == "What about managers?"
    assert entry.rewritten_query == llm.rewritten_query


async def test_handle_message_falls_back_to_original_query_when_rewrite_raises() -> None:
    seed = _seed_remote_work_history()
    llm = FakeLLMService(fail_rewrite=True)
    service, llm, _, audit_log, embedding = _service(
        results=[_result("c1")], llm=llm, chat_history=FakeChatHistoryRepository(seed=seed)
    )

    result = await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="What about managers?"
    )

    # Retrieval still ran, using the original message as a graceful fallback.
    assert embedding.calls[-1] == ["What about managers?"]
    assert result.answer == llm.answer
    [entry] = audit_log.entries
    assert entry.rewritten_query == "What about managers?"


async def test_handle_message_falls_back_to_original_query_when_rewrite_returns_blank() -> None:
    seed = _seed_remote_work_history()
    llm = FakeLLMService(rewritten_query="   ")
    service, llm, _, audit_log, embedding = _service(
        results=[_result("c1")], llm=llm, chat_history=FakeChatHistoryRepository(seed=seed)
    )

    await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="What about managers?"
    )

    assert embedding.calls[-1] == ["What about managers?"]
    [entry] = audit_log.entries
    assert entry.rewritten_query == "What about managers?"


async def test_handle_message_logs_a_warning_when_rewrite_fails(
    caplog: pytest.LogCaptureFixture,
) -> None:
    seed = _seed_remote_work_history()
    llm = FakeLLMService(fail_rewrite=True)
    service, llm, _, _, _ = _service(
        results=[_result("c1")], llm=llm, chat_history=FakeChatHistoryRepository(seed=seed)
    )

    with caplog.at_level(logging.WARNING, logger="app.domain.services.chat_service"):
        await service.handle_message(
            session_id="s1",
            user_id="alice",
            groups=["AllEmployees"],
            message="What about managers?",
        )

    assert any("rewrite" in record.message.lower() for record in caplog.records)


async def test_handle_message_no_retrieval_regression_when_rewrite_is_used() -> None:
    """Even with rewriting in the loop, the normal grounded-answer +
    citations path still works end to end."""
    seed = _seed_remote_work_history()
    service, llm, _, _, _ = _service(
        results=[_result("c1")], chat_history=FakeChatHistoryRepository(seed=seed)
    )

    result = await service.handle_message(
        session_id="s1", user_id="alice", groups=["AllEmployees"], message="What about managers?"
    )

    assert result.answer == llm.answer
    assert [c.document_id for c in result.citations] == ["doc-c1"]
