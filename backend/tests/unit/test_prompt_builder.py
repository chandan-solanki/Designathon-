from datetime import UTC, datetime

from app.domain.models.chat import ChatMessage, Message, MessageRole
from app.domain.models.search_result import SearchResult
from app.domain.services.prompt_builder import NO_ANSWER_RESPONSE, PromptBuilder


def _result(
    chunk_id: str,
    *,
    text: str = "chunk text",
    page: int | None = 1,
    section: str | None = "1. Intro",
    document_name: str = "policy.pdf",
) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        document_name=document_name,
        text=text,
        score=0.9,
        page=page,
        section=section,
    )


def _history_message(role: MessageRole, content: str) -> ChatMessage:
    return ChatMessage(
        id="msg-1",
        session_id="session-1",
        role=role,
        content=content,
        citations=[],
        created_at=datetime.now(UTC),
    )


def test_build_returns_system_message_first_with_grounding_rules() -> None:
    builder = PromptBuilder()

    messages = builder.build(question="What is the policy?", chunks=[_result("c1")], history=[])

    assert messages[0].role == MessageRole.SYSTEM
    assert "ONLY" in messages[0].content
    assert NO_ANSWER_RESPONSE in messages[0].content


def test_build_numbers_context_chunks_in_injection_order_with_no_gaps() -> None:
    builder = PromptBuilder()
    chunks = [_result("c1", text="first chunk"), _result("c2", text="second chunk")]

    messages = builder.build(question="q", chunks=chunks, history=[])

    system_content = messages[0].content
    assert "[1]" in system_content
    assert "[2]" in system_content
    assert system_content.index("[1]") < system_content.index("[2]")
    assert "first chunk" in system_content
    assert "second chunk" in system_content


def test_build_numbers_three_chunks_with_no_gaps() -> None:
    builder = PromptBuilder()
    chunks = [_result("c1"), _result("c2"), _result("c3")]

    messages = builder.build(question="q", chunks=chunks, history=[])

    system_content = messages[0].content
    assert all(f"[{n}]" in system_content for n in (1, 2, 3))
    assert "[4]" not in system_content


def test_build_includes_page_and_section_metadata_in_context() -> None:
    builder = PromptBuilder()
    chunk = _result("c1", page=3, section="2. Benefits", document_name="handbook.pdf")

    messages = builder.build(question="q", chunks=[chunk], history=[])

    assert "page 3" in messages[0].content
    assert "2. Benefits" in messages[0].content
    assert "handbook.pdf" in messages[0].content


def test_build_omits_missing_page_or_section_gracefully() -> None:
    builder = PromptBuilder()
    chunk = _result("c1", page=None, section=None)

    messages = builder.build(question="q", chunks=[chunk], history=[])

    assert "[1]" in messages[0].content
    assert "page" not in messages[0].content


def test_build_appends_history_messages_in_order() -> None:
    builder = PromptBuilder()
    history = [
        _history_message(MessageRole.USER, "first question"),
        _history_message(MessageRole.ASSISTANT, "first answer"),
    ]

    messages = builder.build(question="follow-up", chunks=[_result("c1")], history=history)

    assert [m.content for m in messages[1:3]] == ["first question", "first answer"]
    assert [m.role for m in messages[1:3]] == [MessageRole.USER, MessageRole.ASSISTANT]


def test_build_appends_question_as_final_user_message() -> None:
    builder = PromptBuilder()

    messages = builder.build(question="What is the policy?", chunks=[_result("c1")], history=[])

    assert messages[-1] == Message(role=MessageRole.USER, content="What is the policy?")


def test_build_with_no_chunks_still_produces_a_valid_prompt() -> None:
    builder = PromptBuilder()

    messages = builder.build(question="q", chunks=[], history=[])

    assert messages[0].role == MessageRole.SYSTEM
    assert messages[-1].content == "q"


def test_build_with_no_history_produces_only_system_and_user_messages() -> None:
    builder = PromptBuilder()

    messages = builder.build(question="q", chunks=[_result("c1")], history=[])

    assert len(messages) == 2
    assert [m.role for m in messages] == [MessageRole.SYSTEM, MessageRole.USER]


def test_build_is_deterministic_for_the_same_inputs() -> None:
    builder = PromptBuilder()
    chunks = [_result("c1"), _result("c2")]
    history = [_history_message(MessageRole.USER, "earlier turn")]

    first = builder.build(question="q", chunks=chunks, history=history)
    second = builder.build(question="q", chunks=chunks, history=history)

    assert first == second


def test_build_rewrite_prompt_returns_system_message_first_with_rewrite_instructions() -> None:
    builder = PromptBuilder()

    messages = builder.build_rewrite_prompt(history=[], latest_message="What about managers?")

    assert messages[0].role == MessageRole.SYSTEM
    assert "standalone" in messages[0].content.lower()
    assert "rewrite" in messages[0].content.lower()


def test_build_rewrite_prompt_instructs_the_model_never_to_answer_or_explain() -> None:
    builder = PromptBuilder()

    messages = builder.build_rewrite_prompt(history=[], latest_message="What about managers?")

    system_content = messages[0].content.lower()
    assert "only" in system_content
    assert "no explanation" in system_content
    assert "no answer" in system_content


def test_build_rewrite_prompt_includes_history_messages_in_order() -> None:
    builder = PromptBuilder()
    history = [
        _history_message(MessageRole.USER, "Explain the remote work policy."),
        _history_message(MessageRole.ASSISTANT, "Employees may work remotely up to 3 days/week."),
    ]

    messages = builder.build_rewrite_prompt(history=history, latest_message="What about managers?")

    assert [m.content for m in messages[1:3]] == [
        "Explain the remote work policy.",
        "Employees may work remotely up to 3 days/week.",
    ]
    assert [m.role for m in messages[1:3]] == [MessageRole.USER, MessageRole.ASSISTANT]


def test_build_rewrite_prompt_appends_latest_message_as_final_user_message() -> None:
    builder = PromptBuilder()

    messages = builder.build_rewrite_prompt(history=[], latest_message="What about managers?")

    assert messages[-1] == Message(role=MessageRole.USER, content="What about managers?")


def test_build_rewrite_prompt_with_no_history_produces_only_system_and_user_messages() -> None:
    builder = PromptBuilder()

    messages = builder.build_rewrite_prompt(history=[], latest_message="q")

    assert len(messages) == 2
    assert [m.role for m in messages] == [MessageRole.SYSTEM, MessageRole.USER]


def test_build_rewrite_prompt_never_includes_retrieved_context_or_grounding_rules() -> None:
    """The rewrite prompt is a completely separate prompt from build() — it
    must never mention retrieved context or the answer-generation grounding
    rule, since no retrieval has happened yet at rewrite time."""
    builder = PromptBuilder()

    messages = builder.build_rewrite_prompt(history=[], latest_message="q")

    assert NO_ANSWER_RESPONSE not in messages[0].content
    assert "Context:" not in messages[0].content
