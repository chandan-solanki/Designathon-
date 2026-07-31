from pydantic import BaseModel


class SecurityFilter(BaseModel):
    """Provider-agnostic ACL filter, built by security_filter_builder.build_filter().

    Each VectorSearchService implementation translates this into its own
    filter syntax (Chroma `where` clause vs. Azure Search OData filter),
    both implementing "any tag overlap" matching against this same shape.
    """

    any_of_tags: list[str]


class SearchResult(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    text: str
    score: float
    page: int | None = None
    section: str | None = None
