from app.domain.models.search_result import SecurityFilter
from app.domain.services.security_filter_builder import build_filter


def test_build_filter_wraps_groups_as_any_of_tags() -> None:
    result = build_filter(["Finance", "AllEmployees"])

    assert result == SecurityFilter(any_of_tags=["Finance", "AllEmployees"])


def test_build_filter_handles_empty_groups() -> None:
    result = build_filter([])

    assert result.any_of_tags == []


def test_build_filter_does_not_alias_input_list() -> None:
    groups = ["HR"]
    result = build_filter(groups)
    groups.append("Finance")

    assert result.any_of_tags == ["HR"]
