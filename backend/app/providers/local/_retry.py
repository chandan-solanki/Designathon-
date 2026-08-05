"""Small async retry helper for transient provider failures (roadmap
Sprint 14 §1/§3: "Retry mechanisms" / "Log retries").

Deliberately not a dependency on a third-party retry library (e.g.
tenacity) — this project's dependency list is curated (see
backend/pyproject.toml), and the need here is narrow: retry a bounded
number of times, with exponential backoff, only for exceptions the caller
explicitly names as transient (a dropped connection, a timeout — never a
4xx/malformed-response case, which retrying can't fix).

`attempts=1` (the default on every caller unless it opts in) means "call
once, no retry" — i.e. this helper is a no-op by default, so nothing that
doesn't explicitly ask for retries changes behavior.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def retry_async(
    operation: Callable[[], Awaitable[T]],
    *,
    retryable_exceptions: tuple[type[Exception], ...],
    operation_name: str,
    attempts: int = 1,
    base_delay_seconds: float = 0.5,
) -> T:
    """Calls `operation()` up to `attempts` times, retrying only on
    `retryable_exceptions`, with exponential backoff (`base_delay_seconds *
    2**attempt_index`) between attempts. Any other exception propagates
    immediately, unretried. The final failure (after the last attempt)
    always propagates to the caller — this never swallows an error."""
    last_exc: Exception | None = None
    for attempt in range(1, max(attempts, 1) + 1):
        try:
            return await operation()
        except retryable_exceptions as exc:
            last_exc = exc
            if attempt >= attempts:
                break
            delay = base_delay_seconds * (2 ** (attempt - 1))
            logger.warning(
                "%s failed (attempt %d/%d), retrying in %.2fs: %s",
                operation_name,
                attempt,
                attempts,
                delay,
                exc,
                extra={"provider": operation_name, "retry_attempt": attempt},
            )
            if delay > 0:
                await asyncio.sleep(delay)

    assert last_exc is not None  # the loop body always sets it before falling through
    raise last_exc
