from app.domain.models.search_result import SecurityFilter


def build_filter(groups: list[str]) -> SecurityFilter:
    """The one shared, exported function referenced in roadmap §9 — turns a
    user's group membership into a provider-agnostic filter. Every
    VectorSearchService implementation translates this into its own filter
    syntax, but all of them apply "any tag overlap" semantics against the
    same any_of_tags list, so ACL matching can't drift between providers."""
    return SecurityFilter(any_of_tags=list(groups))
