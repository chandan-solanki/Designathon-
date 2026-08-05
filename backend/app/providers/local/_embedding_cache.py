import hashlib
from collections import OrderedDict

# Caps the cache's memory footprint over a long-running process (roadmap
# Sprint 14 §7 performance review) — without a bound, ingesting many large,
# mostly-unique documents over the process lifetime would grow this dict
# forever. 20,000 entries is generously above a single ingestion run's
# chunk count (~hundreds, per app/domain/services/chunking_service.py's
# ~650-token target) while still bounding memory to a few tens of MB
# (each text-embedding-3-small vector is 1536 floats ≈ 6KB).
_MAX_ENTRIES = 20_000


class EmbeddingCache:
    """In-memory content-hash cache. Re-embedding identical text within the
    same process (e.g. a re-run of ingestion over an unchanged document) is
    a cache hit — never a second API call. See roadmap §4 Sprint 4 Task 2.

    Bounded to _MAX_ENTRIES with least-recently-used eviction (roadmap
    Sprint 14 §7) — a cache hit moves its entry to the most-recently-used
    end, so frequently re-embedded text survives eviction longer than a
    one-off lookup.
    """

    def __init__(self) -> None:
        self._store: OrderedDict[str, list[float]] = OrderedDict()

    def get(self, text: str) -> list[float] | None:
        key = self._key(text)
        value = self._store.get(key)
        if value is not None:
            self._store.move_to_end(key)
        return value

    def set(self, text: str, embedding: list[float]) -> None:
        key = self._key(text)
        self._store[key] = embedding
        self._store.move_to_end(key)
        if len(self._store) > _MAX_ENTRIES:
            self._store.popitem(last=False)

    @staticmethod
    def _key(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
