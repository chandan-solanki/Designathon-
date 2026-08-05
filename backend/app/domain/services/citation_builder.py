import re

from app.domain.models.citation import Citation
from app.domain.models.search_result import SearchResult

_CITATION_MARKER_RE = re.compile(r"\[(\d+)\]")


def build_citations(results: list[SearchResult], answer: str) -> list[Citation]:
    """Maps ranked SearchResults to numbered footer Citations, but only for
    the numbers `answer` actually references via a "[n]" marker.

    Retrieving a chunk is not the same as the model actually grounding its
    answer in it — a chunk can clear the relevance threshold yet still be
    unrelated to what was asked (e.g. a greeting like "hi"), and the model
    may reasonably respond "I couldn't find that information..." without
    citing anything. Showing a Sources footer in that case would falsely
    imply the answer is grounded in a chunk it never actually used. Numbers
    are assigned in the same [1], [2], ... order PromptBuilder injects them
    into the prompt (see roadmap §17), so a "[n]" in `answer` always maps to
    the chunk that was actually retrieved at that position.

    Built directly from retrieval output only — `answer` only filters down
    to the subset of retrieved chunks that were actually cited, it never
    introduces a Citation for a document that wasn't actually retrieved.
    """
    cited_numbers = {int(match) for match in _CITATION_MARKER_RE.findall(answer)}
    return [
        Citation(
            number=number,
            document_id=result.document_id,
            document_name=result.document_name,
            page=result.page,
            section=result.section,
        )
        for number, result in enumerate(results, start=1)
        if number in cited_numbers
    ]
