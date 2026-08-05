from app.providers.local._embedding_cache import EmbeddingCache


def test_get_returns_none_for_an_unseen_text() -> None:
    cache = EmbeddingCache()

    assert cache.get("never seen") is None


def test_set_then_get_round_trips_the_embedding() -> None:
    cache = EmbeddingCache()

    cache.set("hello", [0.1, 0.2, 0.3])

    assert cache.get("hello") == [0.1, 0.2, 0.3]


def test_distinct_texts_do_not_collide() -> None:
    cache = EmbeddingCache()

    cache.set("hello", [0.1])
    cache.set("world", [0.2])

    assert cache.get("hello") == [0.1]
    assert cache.get("world") == [0.2]


def test_evicts_the_least_recently_used_entry_once_over_capacity() -> None:
    cache = EmbeddingCache()
    max_entries = 20_000

    for i in range(max_entries):
        cache.set(f"text-{i}", [float(i)])

    # One more insert should evict "text-0" (the oldest, never re-accessed).
    cache.set("text-overflow", [999.0])

    assert cache.get("text-0") is None
    assert cache.get("text-overflow") == [999.0]
    assert cache.get(f"text-{max_entries - 1}") == [float(max_entries - 1)]


def test_a_read_hit_protects_an_entry_from_eviction() -> None:
    cache = EmbeddingCache()
    max_entries = 20_000

    for i in range(max_entries):
        cache.set(f"text-{i}", [float(i)])

    # Touch "text-0" so it's no longer the least-recently-used entry.
    cache.get("text-0")
    cache.set("text-overflow", [999.0])

    assert cache.get("text-0") == [0.0]
    assert cache.get("text-1") is None
