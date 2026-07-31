import hashlib


class EmbeddingCache:
    """In-memory content-hash cache. Re-embedding identical text within the
    same process (e.g. a re-run of ingestion over an unchanged document) is
    a cache hit — never a second API call. See roadmap §4 Sprint 4 Task 2."""

    def __init__(self) -> None:
        self._store: dict[str, list[float]] = {}

    def get(self, text: str) -> list[float] | None:
        return self._store.get(self._key(text))

    def set(self, text: str, embedding: list[float]) -> None:
        self._store[self._key(text)] = embedding

    @staticmethod
    def _key(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
