import asyncio
import time

import pytest

from app.core.rate_limiter import AsyncRateLimiter, with_retry


async def test_rate_limiter_caps_burst() -> None:
    """A 5-per-second limiter should take ~1s to issue 10 tokens."""
    limiter = AsyncRateLimiter(rate=5, period=1.0)
    start = time.monotonic()
    for _ in range(10):
        await limiter.acquire()
    elapsed = time.monotonic() - start
    # First 5 burst freely, next 5 spaced 0.2s apart → ~1.0s total.
    assert 0.8 < elapsed < 2.0, f"unexpected elapsed: {elapsed:.3f}s"


async def test_rate_limiter_rejects_bad_args() -> None:
    with pytest.raises(ValueError):
        AsyncRateLimiter(rate=0)
    with pytest.raises(ValueError):
        AsyncRateLimiter(rate=10, period=0)


async def test_with_retry_returns_on_success() -> None:
    calls = {"n": 0}

    async def ok() -> str:
        calls["n"] += 1
        return "done"

    result = await with_retry(ok)
    assert result == "done"
    assert calls["n"] == 1


async def test_with_retry_succeeds_after_transient() -> None:
    calls = {"n": 0}

    async def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("boom")
        return "ok"

    result = await with_retry(
        flaky,
        max_retries=3,
        base_delay=0.01,
        retry_on=(ConnectionError,),
    )
    assert result == "ok"
    assert calls["n"] == 3


async def test_with_retry_raises_after_exhaustion() -> None:
    calls = {"n": 0}

    async def always_fail() -> None:
        calls["n"] += 1
        raise ValueError("nope")

    with pytest.raises(ValueError):
        await with_retry(
            always_fail,
            max_retries=2,
            base_delay=0.01,
            retry_on=(ValueError,),
        )
    assert calls["n"] == 3  # initial + 2 retries


async def test_with_retry_does_not_swallow_unmatched() -> None:
    async def wrong_error() -> None:
        raise KeyError("not retryable")

    with pytest.raises(KeyError):
        await with_retry(
            wrong_error,
            max_retries=3,
            base_delay=0.01,
            retry_on=(ConnectionError,),
        )
