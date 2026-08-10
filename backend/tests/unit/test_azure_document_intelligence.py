"""Unit tests for AzureDocumentIntelligenceService, built against real
AnalyzeResult/DocumentParagraph/DocumentTable model instances (these are
plain data containers — compatible with MutableMapping per the SDK's own
docs — so constructing them directly gives higher-fidelity coverage than
mocking dict-shaped responses) and a minimal fake DocumentIntelligenceClient
returning them from begin_analyze_document().
"""

import pytest
from azure.ai.documentintelligence.models import (
    AnalyzeResult,
    BoundingRegion,
    DocumentParagraph,
    DocumentSpan,
    DocumentTable,
    DocumentTableCell,
    ParagraphRole,
)
from azure.core.exceptions import HttpResponseError

from app.domain.exceptions import DocumentIntelligenceError
from app.providers.azure.azure_document_intelligence import AzureDocumentIntelligenceService


def _paragraph(
    content: str, *, offset: int, role: ParagraphRole | None = None, page: int = 1
) -> DocumentParagraph:
    return DocumentParagraph(
        content=content,
        role=role,
        spans=[DocumentSpan(offset=offset, length=len(content))],
        bounding_regions=[BoundingRegion(page_number=page, polygon=[])],
    )


def _cell(content: str, *, row_index: int, column_index: int) -> DocumentTableCell:
    return DocumentTableCell(
        content=content, row_index=row_index, column_index=column_index, spans=[]
    )


def _table(*, offset: int, page: int = 1) -> DocumentTable:
    return DocumentTable(
        row_count=2,
        column_count=2,
        cells=[
            _cell("Name", row_index=0, column_index=0),
            _cell("Group", row_index=0, column_index=1),
            _cell("Alice", row_index=1, column_index=0),
            _cell("Finance", row_index=1, column_index=1),
        ],
        spans=[DocumentSpan(offset=offset, length=1)],
        bounding_regions=[BoundingRegion(page_number=page, polygon=[])],
    )


def _analyze_result(
    paragraphs: list[DocumentParagraph] | None = None,
    tables: list[DocumentTable] | None = None,
) -> AnalyzeResult:
    """AnalyzeResult's stub declares api_version/model_id/string_index_type/
    content/pages as required — real, but irrelevant to what
    AzureDocumentIntelligenceService._extract_blocks() reads (only
    paragraphs/tables). Filled with harmless placeholders here once,
    rather than repeated at every call site below."""
    return AnalyzeResult(
        api_version="2024-11-30",
        model_id="prebuilt-layout",
        string_index_type="textElements",
        content="",
        pages=[],
        paragraphs=paragraphs or [],
        tables=tables or [],
    )


class _FakePoller:
    def __init__(self, result: AnalyzeResult) -> None:
        self._result = result

    async def result(self) -> AnalyzeResult:
        return self._result


class _FakeDocumentIntelligenceClient:
    def __init__(
        self, result: AnalyzeResult | None = None, error: Exception | None = None
    ) -> None:
        self._result = result
        self._error = error
        self.calls: list[tuple[str, object]] = []

    async def begin_analyze_document(
        self, model_id: str, body: object, **kwargs: object
    ) -> _FakePoller:
        self.calls.append((model_id, body))
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return _FakePoller(self._result)


def _service(client: _FakeDocumentIntelligenceClient) -> AzureDocumentIntelligenceService:
    return AzureDocumentIntelligenceService(
        endpoint="https://test.cognitiveservices.azure.com",
        api_key="test-key",
        client=client,  # type: ignore[arg-type]
    )


async def test_parse_extracts_heading_and_body_paragraphs() -> None:
    result = _analyze_result(
        paragraphs=[
            _paragraph("1. Purpose", offset=0, role=ParagraphRole.SECTION_HEADING),
            _paragraph("This policy explains remote work.", offset=20, page=1),
        ]
    )
    service = _service(_FakeDocumentIntelligenceClient(result=result))

    parsed = await service.parse(b"pdf-bytes", "policy.pdf")

    assert parsed.filename == "policy.pdf"
    assert parsed.has_extractable_text is True
    assert len(parsed.blocks) == 2
    assert parsed.blocks[0].text == "1. Purpose"
    assert parsed.blocks[0].is_heading is True
    assert parsed.blocks[1].text == "This policy explains remote work."
    assert parsed.blocks[1].is_heading is False
    assert parsed.blocks[1].page == 1


async def test_parse_calls_prebuilt_layout_model() -> None:
    client = _FakeDocumentIntelligenceClient(result=_analyze_result())
    service = _service(client)

    await service.parse(b"pdf-bytes", "policy.pdf")

    assert client.calls[0][0] == "prebuilt-layout"


async def test_parse_skips_page_furniture_roles() -> None:
    result = _analyze_result(
        paragraphs=[
            _paragraph("Page 3", offset=0, role=ParagraphRole.PAGE_NUMBER),
            _paragraph("Acme Corp Confidential", offset=10, role=ParagraphRole.PAGE_HEADER),
            _paragraph("Real content.", offset=20),
        ]
    )
    service = _service(_FakeDocumentIntelligenceClient(result=result))

    parsed = await service.parse(b"pdf-bytes", "policy.pdf")

    assert [block.text for block in parsed.blocks] == ["Real content."]


async def test_parse_linearizes_a_table_into_a_row_major_text_block() -> None:
    result = _analyze_result(tables=[_table(offset=0)])
    service = _service(_FakeDocumentIntelligenceClient(result=result))

    parsed = await service.parse(b"pdf-bytes", "roster.pdf")

    assert len(parsed.blocks) == 1
    assert parsed.blocks[0].text == "Name | Group\nAlice | Finance"
    assert parsed.blocks[0].is_heading is False


async def test_parse_merges_paragraphs_and_tables_in_document_reading_order() -> None:
    # Table's span offset (15) falls between the two headings' offsets (0
    # and 30) — it must land right after "Section A" and before "Section
    # B", not simply appended after every paragraph.
    result = _analyze_result(
        paragraphs=[
            _paragraph("Section A", offset=0, role=ParagraphRole.SECTION_HEADING),
            _paragraph("Section B", offset=30, role=ParagraphRole.SECTION_HEADING),
        ],
        tables=[_table(offset=15)],
    )
    service = _service(_FakeDocumentIntelligenceClient(result=result))

    parsed = await service.parse(b"pdf-bytes", "doc.pdf")

    assert [block.text for block in parsed.blocks] == [
        "Section A",
        "Name | Group\nAlice | Finance",
        "Section B",
    ]


async def test_parse_reports_no_extractable_text_for_an_empty_result() -> None:
    result = _analyze_result()
    service = _service(_FakeDocumentIntelligenceClient(result=result))

    parsed = await service.parse(b"scanned-image-bytes", "scan.pdf")

    assert parsed.has_extractable_text is False
    assert parsed.blocks == []


async def test_parse_raises_document_intelligence_error_on_http_failure() -> None:
    client = _FakeDocumentIntelligenceClient(error=HttpResponseError("service unavailable"))
    service = _service(client)

    with pytest.raises(DocumentIntelligenceError, match="analysis failed"):
        await service.parse(b"pdf-bytes", "policy.pdf")
