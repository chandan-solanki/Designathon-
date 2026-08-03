from app.domain.models.chat import ChatMessage, Message, MessageRole
from app.domain.models.search_result import SearchResult

NO_ANSWER_RESPONSE = "I couldn't find that information in the uploaded documents."

_SYSTEM_INSTRUCTIONS = (
    "You are an enterprise knowledge assistant. Answer the user's question "
    "using ONLY the numbered context excerpts below, retrieved from the "
    "organization's indexed documents. Never use outside knowledge, and "
    "never invent or hallucinate facts that are not present in the context. "
    "Cite every claim inline with the matching [n] marker from the context "
    f'below. If the answer is not present in the context, respond with '
    f'exactly: "{NO_ANSWER_RESPONSE}"'
)

_REWRITE_SYSTEM_INSTRUCTIONS = (
    "Given the conversation history below and the user's latest message, "
    "rewrite the latest message into a fully standalone question that can "
    "be understood with no conversation context at all. Resolve pronouns "
    'and implicit references — for example, after a question about "the '
    'remote work policy", the follow-up "What about managers?" becomes '
    '"What does the remote work policy say about managers?". If the '
    "latest message is already standalone, output it unchanged. "
    "Output ONLY the rewritten question text: no explanation, no answer "
    "to the question, no quotation marks, no preamble."
)


class PromptBuilder:
    """Assembles one structured prompt — grounding rules, numbered
    retrieved context, trimmed conversation history, and the user's
    question — into the `list[Message]` shape `LLMService.complete()`
    expects (see roadmap §15).

    Pure and stateless: no dependency on ChatService or any provider, so
    it's fully unit-testable without an LLM call. History trimming
    (HISTORY_MAX_TURNS / HISTORY_TOKEN_BUDGET) is the caller's
    responsibility, applied before `build()` is called — this class only
    assembles whatever history it's handed.
    """

    def build(
        self, *, question: str, chunks: list[SearchResult], history: list[ChatMessage]
    ) -> list[Message]:
        messages = [Message(role=MessageRole.SYSTEM, content=_build_system_content(chunks))]
        messages.extend(Message(role=turn.role, content=turn.content) for turn in history)
        messages.append(Message(role=MessageRole.USER, content=question))
        return messages

    def build_rewrite_prompt(
        self, *, history: list[ChatMessage], latest_message: str
    ) -> list[Message]:
        """Builds the standalone-query rewrite prompt (see Sprint 8
        roadmap) — a separate, independent prompt from build(), never used
        for answer generation and never containing retrieved context.
        Instructs the LLM to output only the rewritten question, never an
        answer or explanation. ChatService uses the result only to query
        SearchService; the original `latest_message` is what's persisted
        to conversation history and shown to the user.
        """
        messages = [Message(role=MessageRole.SYSTEM, content=_REWRITE_SYSTEM_INSTRUCTIONS)]
        messages.extend(Message(role=turn.role, content=turn.content) for turn in history)
        messages.append(Message(role=MessageRole.USER, content=latest_message))
        return messages


def _build_system_content(chunks: list[SearchResult]) -> str:
    if not chunks:
        return f"{_SYSTEM_INSTRUCTIONS}\n\nContext: (no relevant documents were retrieved)"
    context_lines = [_format_chunk(index, chunk) for index, chunk in enumerate(chunks, start=1)]
    return f"{_SYSTEM_INSTRUCTIONS}\n\nContext:\n" + "\n".join(context_lines)


def _format_chunk(number: int, chunk: SearchResult) -> str:
    return f"[{number}] ({chunk.document_name}{_format_location(chunk)}): {chunk.text}"


def _format_location(chunk: SearchResult) -> str:
    parts = []
    if chunk.page is not None:
        parts.append(f"page {chunk.page}")
    if chunk.section:
        parts.append(chunk.section)
    return f", {', '.join(parts)}" if parts else ""
