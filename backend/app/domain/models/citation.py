from pydantic import BaseModel


class Citation(BaseModel):
    """One footer entry, keyed by its [n] marker in a generated answer."""

    number: int
    document_id: str
    document_name: str
    page: int | None = None
    section: str | None = None
    source_uri: str | None = None
