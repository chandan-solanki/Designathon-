from dataclasses import dataclass
from uuid import uuid4

import tiktoken

from app.domain.models.chunk import Chunk
from app.domain.models.document import ParsedDocument, ParsedTextBlock

_ENCODING_NAME = "cl100k_base"
_TARGET_CHUNK_TOKENS = 650
_MAX_CHUNK_TOKENS = 800
_OVERLAP_TOKENS = 100


@dataclass
class _Section:
    heading: str | None
    page: int | None
    text: str


class ChunkingService:
    """Splits a ParsedDocument into ~500-800 token chunks with ~100 token
    overlap, preferring section/heading boundaries over arbitrary cutoffs
    (see roadmap §12). Pure logic — not a provider, no interface, since
    chunking behavior doesn't vary between local and Azure."""

    def __init__(self) -> None:
        self._encoding = tiktoken.get_encoding(_ENCODING_NAME)

    def chunk(
        self,
        *,
        document_id: str,
        document_name: str,
        acl_tags: list[str],
        parsed_document: ParsedDocument,
    ) -> list[Chunk]:
        sections = _group_into_sections(parsed_document.blocks)

        chunks: list[Chunk] = []
        chunk_index = 0
        for section in sections:
            tokens = self._encoding.encode(section.text)
            for window in _window_tokens(tokens):
                chunks.append(
                    Chunk(
                        id=str(uuid4()),
                        document_id=document_id,
                        document_name=document_name,
                        text=self._encoding.decode(window),
                        chunk_index=chunk_index,
                        acl_tags=acl_tags,
                        page=section.page,
                        section=section.heading,
                    )
                )
                chunk_index += 1
        return chunks


def _group_into_sections(blocks: list[ParsedTextBlock]) -> list[_Section]:
    """Groups blocks by heading, so chunking below only ever splits within a
    section — never across one — and degrades gracefully to a single
    "section" when the parser found no heading structure at all."""
    sections: list[_Section] = []
    heading: str | None = None
    section_page: int | None = None
    body_parts: list[str] = []

    def flush() -> None:
        combined = " ".join(body_parts).strip()
        if combined:
            sections.append(_Section(heading=heading, page=section_page, text=combined))
        body_parts.clear()

    for block in blocks:
        if block.is_heading:
            flush()
            heading = block.text
            section_page = block.page
        else:
            if not body_parts and heading is None:
                section_page = block.page
            body_parts.append(block.text)
    flush()
    return sections


def _window_tokens(tokens: list[int]) -> list[list[int]]:
    """Slides a _TARGET_CHUNK_TOKENS-wide window over tokens with
    _OVERLAP_TOKENS of overlap between consecutive windows. A section
    shorter than _MAX_CHUNK_TOKENS is returned whole, as a single window."""
    if len(tokens) <= _MAX_CHUNK_TOKENS:
        return [tokens]

    windows: list[list[int]] = []
    step = _TARGET_CHUNK_TOKENS - _OVERLAP_TOKENS
    start = 0
    while start < len(tokens):
        end = min(start + _TARGET_CHUNK_TOKENS, len(tokens))
        windows.append(tokens[start:end])
        if end == len(tokens):
            break
        start += step
    return windows
