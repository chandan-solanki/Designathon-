from datetime import UTC, datetime

"""SQLite (via SQLAlchemy's pysqlite/aiosqlite dialect) has no native
timezone-aware timestamp type — round-tripping a tz-aware datetime through it
silently drops the offset on read-back. Every Sqlite*Repository normalizes to
naive-UTC on write and reattaches UTC on read so domain models always see the
tz-aware datetimes the rest of the app (e.g. `datetime.now(UTC)` in
ingestion_service.py) already assumes.
"""


def to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def to_aware_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value
    return value.replace(tzinfo=UTC)
