from app.domain.models.document import ParsedDocument, ParsedTextBlock
from app.domain.services.chunking_service import ChunkingService, _window_tokens


def test_short_sections_each_become_one_chunk_and_never_merge() -> None:
    parsed = ParsedDocument(
        filename="doc.pdf",
        has_extractable_text=True,
        blocks=[
            ParsedTextBlock(text="1. Purpose", page=1, is_heading=True),
            ParsedTextBlock(text="This is a short purpose statement.", page=1),
            ParsedTextBlock(text="2. Scope", page=1, is_heading=True),
            ParsedTextBlock(text="This is a short scope statement.", page=2),
        ],
    )
    service = ChunkingService()

    chunks = service.chunk(
        document_id="doc-1",
        document_name="doc.pdf",
        acl_tags=["AllEmployees"],
        parsed_document=parsed,
    )

    assert len(chunks) == 2
    assert chunks[0].section == "1. Purpose"
    assert chunks[0].page == 1
    assert "purpose statement" in chunks[0].text
    assert chunks[1].section == "2. Scope"
    assert chunks[1].page == 1  # section page = the heading's page, not the body block's
    assert [c.chunk_index for c in chunks] == [0, 1]
    assert all(c.document_id == "doc-1" and c.acl_tags == ["AllEmployees"] for c in chunks)


def test_long_section_splits_into_multiple_chunks_within_target_range() -> None:
    long_text = " ".join(f"word{i}" for i in range(3000))
    parsed = ParsedDocument(
        filename="doc.pdf",
        has_extractable_text=True,
        blocks=[
            ParsedTextBlock(text="1. Long Section", page=1, is_heading=True),
            ParsedTextBlock(text=long_text, page=1),
        ],
    )
    service = ChunkingService()

    chunks = service.chunk(
        document_id="doc-1", document_name="doc.pdf", acl_tags=[], parsed_document=parsed
    )

    assert len(chunks) > 1
    assert all(chunk.section == "1. Long Section" for chunk in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    for chunk in chunks[:-1]:
        token_count = len(service._encoding.encode(chunk.text))
        assert 500 <= token_count <= 800


def test_window_tokens_produces_overlapping_windows_covering_full_range() -> None:
    tokens = list(range(3000))

    windows = _window_tokens(tokens)

    assert len(windows) > 1
    for first, second in zip(windows, windows[1:], strict=False):
        assert first[-100:] == second[:100]
    assert windows[0][0] == tokens[0]
    assert windows[-1][-1] == tokens[-1]


def test_window_tokens_returns_single_window_when_under_max() -> None:
    tokens = list(range(200))

    windows = _window_tokens(tokens)

    assert windows == [tokens]


def test_no_headings_falls_back_to_single_section() -> None:
    parsed = ParsedDocument(
        filename="doc.docx",
        has_extractable_text=True,
        blocks=[
            ParsedTextBlock(text="Just a plain paragraph with no structure."),
            ParsedTextBlock(text="Another plain paragraph."),
        ],
    )
    service = ChunkingService()

    chunks = service.chunk(
        document_id="doc-2", document_name="doc.docx", acl_tags=[], parsed_document=parsed
    )

    assert len(chunks) == 1
    assert chunks[0].section is None
    assert "plain paragraph" in chunks[0].text


def test_empty_document_returns_no_chunks() -> None:
    parsed = ParsedDocument(filename="empty.pdf", has_extractable_text=False, blocks=[])
    service = ChunkingService()

    chunks = service.chunk(
        document_id="doc-3", document_name="empty.pdf", acl_tags=[], parsed_document=parsed
    )

    assert chunks == []
