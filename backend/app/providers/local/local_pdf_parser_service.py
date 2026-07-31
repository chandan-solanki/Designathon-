import io
import re

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.domain.interfaces.document_parser_service import DocumentParserService
from app.domain.models.document import ParsedDocument, ParsedTextBlock

_HEADING_PATTERN = re.compile(r"^\d+(\.\d+)*\.?\s+\S.{0,78}$")


class LocalPdfParserService(DocumentParserService):
    """Extracts text from PDF and DOCX files.

    PDFs use a regex heuristic (numbered headings, e.g. "1. Purpose") to
    detect section boundaries, since pypdf returns plain text with no style
    information. DOCX files use the document's real Heading paragraph
    styles instead, which is far more reliable.

    A PDF with no extractable text (e.g. a scanned image with no text
    layer) returns has_extractable_text=False and an empty blocks list,
    rather than a silent empty string, so IngestionService (Sprint 4) can
    route it to a failed status instead of indexing zero chunks.
    """

    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        if filename.lower().endswith(".docx"):
            return self._parse_docx(content, filename)
        return self._parse_pdf(content, filename)

    def _parse_pdf(self, content: bytes, filename: str) -> ParsedDocument:
        reader = PdfReader(io.BytesIO(content))
        items: list[tuple[str, int | None, bool]] = []
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            for line in text.splitlines():
                stripped = line.strip()
                if stripped:
                    items.append((stripped, page_number, bool(_HEADING_PATTERN.match(stripped))))

        blocks = _build_blocks(items)
        has_text = any(block.text.strip() for block in blocks)
        return ParsedDocument(filename=filename, blocks=blocks, has_extractable_text=has_text)

    def _parse_docx(self, content: bytes, filename: str) -> ParsedDocument:
        document = DocxDocument(io.BytesIO(content))
        items: list[tuple[str, int | None, bool]] = []
        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue
            is_heading = paragraph.style is not None and paragraph.style.name.startswith(
                "Heading"
            )
            items.append((text, None, is_heading))

        blocks = _build_blocks(items)
        has_text = any(block.text.strip() for block in blocks)
        return ParsedDocument(filename=filename, blocks=blocks, has_extractable_text=has_text)


def _build_blocks(items: list[tuple[str, int | None, bool]]) -> list[ParsedTextBlock]:
    """Groups a flat stream of (text, page, is_heading) items into blocks,
    merging consecutive non-heading items into one paragraph block per
    section. Shared by both the PDF and DOCX parsing paths."""
    blocks: list[ParsedTextBlock] = []
    current_section: str | None = None
    buffer: list[str] = []
    buffer_page: int | None = None

    def flush() -> None:
        if buffer:
            blocks.append(
                ParsedTextBlock(
                    text=" ".join(buffer),
                    page=buffer_page,
                    section=current_section,
                    is_heading=False,
                )
            )
            buffer.clear()

    for text, page, is_heading in items:
        if is_heading:
            flush()
            current_section = text
            blocks.append(ParsedTextBlock(text=text, page=page, is_heading=True))
        else:
            if not buffer:
                buffer_page = page
            buffer.append(text)
    flush()
    return blocks
