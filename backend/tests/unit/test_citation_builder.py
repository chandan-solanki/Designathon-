from app.domain.models.search_result import SearchResult
from app.domain.services.citation_builder import build_citations


def _result(
    chunk_id: str,
    *,
    document_id: str,
    document_name: str,
    page: int | None,
    section: str | None,
) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        document_id=document_id,
        document_name=document_name,
        text="some retrieved text",
        score=0.9,
        page=page,
        section=section,
    )


def test_build_citations_numbers_in_injection_order_starting_at_one() -> None:
    results = [
        _result("c1", document_id="doc-1", document_name="policy.pdf", page=1, section="Intro"),
        _result(
            "c2", document_id="doc-2", document_name="handbook.pdf", page=5, section="Benefits"
        ),
    ]

    citations = build_citations(results, "See [1] and [2].")

    assert [c.number for c in citations] == [1, 2]


def test_build_citations_maps_fields_from_search_result() -> None:
    result = _result(
        "c1", document_id="doc-1", document_name="policy.pdf", page=3, section="2. Benefits"
    )

    [citation] = build_citations([result], "The answer is here [1].")

    assert citation.document_id == "doc-1"
    assert citation.document_name == "policy.pdf"
    assert citation.page == 3
    assert citation.section == "2. Benefits"


def test_build_citations_with_no_results_returns_empty_list() -> None:
    assert build_citations([], "anything") == []


def test_build_citations_never_references_a_document_outside_the_retrieved_set() -> None:
    result = _result("c1", document_id="doc-1", document_name="policy.pdf", page=None, section=None)

    citations = build_citations([result], "Answer [1].")

    assert {c.document_id for c in citations} == {"doc-1"}


def test_build_citations_numbering_matches_prompt_builder_injection_order() -> None:
    results = [
        _result("c1", document_id="doc-1", document_name="a.pdf", page=1, section=None),
        _result("c2", document_id="doc-2", document_name="b.pdf", page=2, section=None),
        _result("c3", document_id="doc-3", document_name="c.pdf", page=3, section=None),
    ]

    citations = build_citations(results, "[1] [2] [3]")

    assert [c.number for c in citations] == [1, 2, 3]
    assert [c.document_id for c in citations] == ["doc-1", "doc-2", "doc-3"]


def test_build_citations_omits_a_retrieved_chunk_the_answer_never_cited() -> None:
    """Retrieval clearing the relevance threshold doesn't mean the model
    actually grounded its answer in that chunk (e.g. a greeting like "hi"
    can still surface a weak match) — a Sources footer should never imply
    an answer is grounded in a chunk it never referenced."""
    results = [
        _result("c1", document_id="doc-1", document_name="a.pdf", page=1, section=None),
        _result("c2", document_id="doc-2", document_name="b.pdf", page=2, section=None),
    ]

    citations = build_citations(results, "Only the first source is relevant [1].")

    assert [c.number for c in citations] == [1]
    assert [c.document_id for c in citations] == ["doc-1"]


def test_build_citations_returns_no_citations_when_the_answer_cites_nothing() -> None:
    results = [_result("c1", document_id="doc-1", document_name="a.pdf", page=1, section=None)]

    citations = build_citations(
        results, "I couldn't find that information in the uploaded documents."
    )

    assert citations == []


def test_build_citations_ignores_an_out_of_range_marker_in_the_answer() -> None:
    result = _result("c1", document_id="doc-1", document_name="a.pdf", page=1, section=None)

    citations = build_citations([result], "See [1] and [9].")

    assert [c.number for c in citations] == [1]
