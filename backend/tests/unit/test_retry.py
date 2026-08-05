import pytest

from app.providers.local._retry import retry_async


class _FlakyError(Exception):
    pass


class _OtherError(Exception):
    pass


async def test_succeeds_on_the_first_attempt_without_retrying() -> None:
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        return "ok"

    result = await retry_async(
        operation, retryable_exceptions=(_FlakyError,), operation_name="test", attempts=3
    )

    assert result == "ok"
    assert calls == 1


async def test_default_attempts_of_one_never_retries() -> None:
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        raise _FlakyError("nope")

    with pytest.raises(_FlakyError):
        await retry_async(operation, retryable_exceptions=(_FlakyError,), operation_name="test")

    assert calls == 1


async def test_recovers_after_transient_failures_within_the_attempt_budget() -> None:
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise _FlakyError("still flaky")
        return "recovered"

    result = await retry_async(
        operation,
        retryable_exceptions=(_FlakyError,),
        operation_name="test",
        attempts=3,
        base_delay_seconds=0,
    )

    assert result == "recovered"
    assert calls == 3


async def test_raises_the_final_failure_once_attempts_are_exhausted() -> None:
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        raise _FlakyError(f"attempt {calls}")

    with pytest.raises(_FlakyError, match="attempt 3"):
        await retry_async(
            operation,
            retryable_exceptions=(_FlakyError,),
            operation_name="test",
            attempts=3,
            base_delay_seconds=0,
        )

    assert calls == 3


async def test_non_retryable_exception_propagates_immediately() -> None:
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        raise _OtherError("not retryable")

    with pytest.raises(_OtherError):
        await retry_async(
            operation,
            retryable_exceptions=(_FlakyError,),
            operation_name="test",
            attempts=3,
            base_delay_seconds=0,
        )

    assert calls == 1
