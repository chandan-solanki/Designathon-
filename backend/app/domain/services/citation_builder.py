from app.domain.models.citation import Citation
from app.domain.models.search_result import SearchResult


def build_citations(results: list[SearchResult]) -> list[Citation]:
    """Maps ranked SearchResults to numbered footer Citations, in the same
    [1], [2], ... order PromptBuilder injects them into the prompt (see
    roadmap §17) — so citation numbers in a generated answer always match
    the chunk that was actually retrieved for this query.

    Built directly from retrieval output only (never from the LLM's
    output), so a citation can never reference a document that wasn't
    actually retrieved — nothing here can fabricate a citation.
    """
    return [
        Citation(
            number=number,
            document_id=result.document_id,
            document_name=result.document_name,
            page=result.page,
            section=result.section,
        )
        for number, result in enumerate(results, start=1)
    ]
