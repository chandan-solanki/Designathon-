from abc import ABC, abstractmethod

from app.domain.models.document import ParsedDocument


class DocumentParserService(ABC):
    """Extracts text/structure from a raw file. Local: pypdf/pdfplumber/python-docx.
    Azure: AI Document Intelligence."""

    @abstractmethod
    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        ...
