"""Rate limiting and retry helpers — kept dependency-free so the worker can use
them without pulling in tenacity/aiohttp/etc.

Two primitives:
- AsyncRateLimiter: token-bucket. Caps calls to `rate` per `period` seconds.
- with_retry: wraps an async thunk in exponential backoff retry.
"""

from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable, TypeVar

T = TypeVar("T")


class AsyncRateLimiter:
    """Token-bucket rate limiter for asyncio.

    Capacity = `rate`, refill rate = `rate` tokens per `period` seconds.
    A call to `acquire()` blocks until a token is available, then consumes one.
    Thread-safe across asyncio tasks via an internal Lock.
    """

    def __init__(self, rate: int, period: float = 60.0) -> None:
        if rate <= 0:
            raise ValueError("rate must be > 0")
        if period <= 0:
            raise ValueError("period must be > 0")
        self.rate = rate
        self.period = period
        self._tokens = float(rate)
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            await self._refill_and_consume()

    async def _refill_and_consume(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(
            float(self.rate),
            self._tokens + elapsed * (self.rate / self.period),
        )
        self._last_refill = now

        if self._tokens < 1.0:
            # How long until we have one full token.
            deficit = 1.0 - self._tokens
            wait = deficit * (self.period / self.rate)
            await asyncio.sleep(wait)
            self._tokens = 0.0
            self._last_refill = time.monotonic()
        else:
            self._tokens -= 1.0


async def with_retry(
    func: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
    on_retry: Callable[[int, BaseException], None] | None = None,
) -> T:
    """Execute an async callable with exponential backoff.

    Tries the call up to `max_retries + 1` times. Sleeps base_delay * 2^attempt
    between attempts (capped at max_delay). Only retries on exceptions whose
    type is in `retry_on`. The final exception is re-raised after the last
    attempt.
    """
    last_exc: BaseException | None = None
    for attempt in range(max_retries + 1):
        try:
            return await func()
        except retry_on as e:
            last_exc = e
            if attempt >= max_retries:
                break
            if on_retry is not None:
                try:
                    on_retry(attempt, e)
                except Exception:
                    pass
            delay = min(max_delay, base_delay * (2 ** attempt))
            await asyncio.sleep(delay)
    # last_exc cannot be None at this point because the loop ran at least once.
    assert last_exc is not None
    raise last_exc
