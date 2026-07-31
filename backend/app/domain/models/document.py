from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    PARSING = "parsing"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    INDEXED = "indexed"
    FAILED = "failed"


class Document(BaseModel):
    id: str
    filename: str
    content_type: str
    storage_uri: str
    acl_tags: list[str]
    status: DocumentStatus
    uploaded_by: str
    uploaded_at: datetime
    updated_at: datetime
    error_message: str | None = None


class ParsedTextBlock(BaseModel):
    """One unit of text extracted from a source document by a DocumentParserService."""

    text: str
    page: int | None = None
    section: str | None = None
    is_heading: bool = False


class ParsedDocument(BaseModel):
    """Output of DocumentParserService.parse().

    has_extractable_text is explicit (not inferred from an empty blocks list)
    so a genuinely empty document and a "no text layer, needs OCR" scanned
    document are never confused with each other.
    """

    filename: str
    blocks: list[ParsedTextBlock] = Field(default_factory=list)
    has_extractable_text: bool
