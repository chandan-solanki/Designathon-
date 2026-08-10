import io
import logging

from azure.ai.documentintelligence.aio import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import (
    AnalyzeResult,
    DocumentParagraph,
    DocumentTable,
    ParagraphRole,
)
from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import HttpResponseError

from app.domain.exceptions import DocumentIntelligenceError
from app.domain.interfaces.document_parser_service import DocumentParserService
from app.domain.models.document import ParsedDocument, ParsedTextBlock

# Paragraph roles that are running page furniture, not real document
# content — dropped entirely rather than turned into a ParsedTextBlock, so
# a page number or running header/footer never becomes its own chunk.
_SKIPPED_ROLES = {ParagraphRole.PAGE_HEADER, ParagraphRole.PAGE_FOOTER, ParagraphRole.PAGE_NUMBER}
_HEADING_ROLES = {ParagraphRole.TITLE, ParagraphRole.SECTION_HEADING}

_ContentElement = DocumentParagraph | DocumentTable

logger = logging.getLogger(__name__)


class AzureDocumentIntelligenceServiceError(DocumentIntelligenceError):
    """Raised when Azure AI Document Intelligence can't be reached or
    returns a result parse() can't use. Subclasses DocumentIntelligenceError
    (see app/domain/exceptions.py) so a failure here is automatically
    recognized by the centralized FastAPI exception handler (502) with no
    per-provider wiring needed in app/api/error_handlers.py."""


class AzureDocumentIntelligenceService(DocumentParserService):
    """Azure AI Document Intelligence-backed DocumentParserService (roadmap
    Sprint 15 §3) — the Azure counterpart to LocalPdfParserService, using
    the prebuilt-layout model for text, tables, reading order, and OCR.

    Unlike LocalPdfParserService, this needs no filename-based PDF/DOCX
    branch: prebuilt-layout accepts both natively (and scanned PDFs/images,
    via built-in OCR — LocalPdfParserService's pypdf can't extract text
    from a scan at all, which is exactly the gap CLAUDE.md calls out for
    Document Intelligence to fill). Paragraphs and tables are merged back
    into one reading-order stream by sorting on each element's first
    `spans[0].offset` — the same underlying document-content offset both
    element types are anchored to — rather than emitting all tables after
    all paragraphs, so a table is attributed to the heading that actually
    precedes it once ChunkingService groups blocks into sections.

    A table has no ParsedTextBlock field of its own to preserve row/column
    structure, so each table is linearized into one block: one line per
    row, cells joined with " | ".

    parse() translates any azure.core HttpResponseError into
    AzureDocumentIntelligenceServiceError (roadmap Sprint 14 §1's
    provider-error pattern), so callers never need to know this is backed
    by Document Intelligence specifically.
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        client: DocumentIntelligenceClient | None = None,
    ) -> None:
        self._client = client or DocumentIntelligenceClient(
            endpoint=endpoint, credential=AzureKeyCredential(api_key)
        )

    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        try:
            poller = await self._client.begin_analyze_document(
                "prebuilt-layout", body=io.BytesIO(content)
            )
            result = await poller.result()
        except HttpResponseError as exc:
            logger.error(
                "Azure Document Intelligence analysis failed",
                exc_info=True,
                # "document_name", not "filename" — LogRecord already has a
                # `filename` attribute (the source .py file of the log
                # call itself), and stdlib logging's Logger.makeRecord()
                # raises KeyError("Attempt to overwrite 'filename'...")
                # for any `extra` key that collides with an attribute
                # already on the record, before this log call even reaches
                # JsonFormatter (see app/core/logging.py).
                extra={"provider": "azure_docintel", "document_name": filename},
            )
            raise AzureDocumentIntelligenceServiceError(
                f"Azure Document Intelligence analysis failed for {filename!r}: {exc}"
            ) from exc

        blocks = _extract_blocks(result)
        has_text = any(block.text.strip() for block in blocks)
        return ParsedDocument(filename=filename, blocks=blocks, has_extractable_text=has_text)


def _extract_blocks(result: AnalyzeResult) -> list[ParsedTextBlock]:
    blocks: list[ParsedTextBlock] = []
    for element in _in_reading_order(result):
        if isinstance(element, DocumentTable):
            blocks.append(_table_to_block(element))
        else:
            block = _paragraph_to_block(element)
            if block is not None:
                blocks.append(block)
    return blocks


def _in_reading_order(result: AnalyzeResult) -> list[_ContentElement]:
    tagged: list[tuple[int, _ContentElement]] = []
    for paragraph in result.paragraphs or []:
        tagged.append((_first_offset(paragraph), paragraph))
    for table in result.tables or []:
        tagged.append((_first_offset(table), table))
    tagged.sort(key=lambda pair: pair[0])
    return [element for _, element in tagged]


def _first_offset(element: _ContentElement) -> int:
    if not element.spans:
        return 0
    return element.spans[0].offset


def _first_page(element: _ContentElement) -> int | None:
    if not element.bounding_regions:
        return None
    return element.bounding_regions[0].page_number


def _paragraph_to_block(paragraph: DocumentParagraph) -> ParsedTextBlock | None:
    if paragraph.role in _SKIPPED_ROLES:
        return None
    text = paragraph.content.strip()
    if not text:
        return None
    return ParsedTextBlock(
        text=text, page=_first_page(paragraph), is_heading=paragraph.role in _HEADING_ROLES
    )


def _table_to_block(table: DocumentTable) -> ParsedTextBlock:
    return ParsedTextBlock(text=_table_to_text(table), page=_first_page(table), is_heading=False)


def _table_to_text(table: DocumentTable) -> str:
    grid: dict[tuple[int, int], str] = {
        (cell.row_index, cell.column_index): cell.content.strip() for cell in table.cells
    }
    rows = [
        " | ".join(grid.get((row, col), "") for col in range(table.column_count))
        for row in range(table.row_count)
    ]
    return "\n".join(rows)
