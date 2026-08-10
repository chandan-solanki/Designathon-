"""Cosmos DB stores plain JSON, so a datetime must round-trip through an
ISO 8601 string. Unlike SQLite (see providers/local/_sqlite_datetime.py),
Cosmos loses no tzinfo doing this — but every Cosmos*Repository still goes
through this one shared helper so the wire format can't drift between them.
"""

from datetime import datetime


def to_iso(value: datetime) -> str:
    return value.isoformat()


def from_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)
