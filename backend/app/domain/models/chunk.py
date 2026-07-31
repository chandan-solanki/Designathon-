from pydantic import BaseModel


class Chunk(BaseModel):
    id: str
    document_id: str
    document_name: str
    text: str
    chunk_index: int
    acl_tags: list[str]
    page: int | None = None
    section: str | None = None


class EmbeddedChunk(Chunk):
    embedding: list[float]
