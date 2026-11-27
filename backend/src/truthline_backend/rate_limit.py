"""Client-side rate limiting, so we stay under paid-API quotas."""

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable, Sequence
from typing import NamedTuple, Protocol, runtime_checkable

logger = logging.getLogger(__name__)


class RateLimit(NamedTuple):
    """At most `max_calls` calls in any `period` seconds.

    When calls are acquired with a cost (such as their token count),
    `max_calls` is the most total cost allowed in the period instead.
    """

    max_calls: int
    period: float


class RateLimitExceeded(RuntimeError):
    """Raised when a call would have to wait longer than allowed."""


class QuotaUsedUp(RateLimitExceeded):
    """A limit won't refill soon enough to wait for, such as a daily one."""


class RateLimiter(Protocol):
    """Holds calls back until a provider's limits allow them."""

    async def acquire(self, cost: float = 1) -> None:
        """Wait until a call costing `cost` is allowed, then record it."""


@runtime_checkable
class RefundableRateLimiter(RateLimiter, Protocol):
    """A limiter that can give back cost a call was charged but didn't use."""

    def refund(self, cost: float) -> None:
        """Give `cost` back, for example tokens a call turned out not to use."""


def _check_cost(name: str, limits: Sequence[RateLimit], cost: float) -> None:
    """Raise if `cost` is more than one of the limits allows at all."""
    for limit in limits:
        if cost > limit.max_calls:
            raise RateLimitExceeded(
                f"{name}: a call costing {cost:.0f} is over the limit "
                f"of {limit.max_calls} per {limit.period:.0f} s"
            )


class SlidingWindowRateLimiter:
    """Delays calls so none of the given limits is exceeded.

    Share one instance between everything that uses the same API key and
    model, since the provider counts them together. Counts only live in this
    process, so another process using the same key (such as an evaluation
    script) is not seen.
    """

    def __init__(
        self,
        name: str,
        limits: Sequence[RateLimit],
        max_wait: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._name = name
        self._limits = limits
        self._max_wait = max_wait
        self._clock = clock
        self._sleep = sleep
        self._longest_period = max(limit.period for limit in limits)
        # (time, cost) of each recorded call, oldest first.
        self._calls: deque[tuple[float, float]] = deque()

    async def acquire(self, cost: float = 1) -> None:
        """Wait until a call costing `cost` is allowed, then record it.

        Raises `RateLimitExceeded` instead of waiting more than `max_wait`
        seconds (for example when a daily quota is used up), or straight away
        if `cost` is more than a limit allows at all.
        """
        _check_cost(self._name, self._limits, cost)
        while True:
            # No await between checking and recording, so concurrent callers
            # on the same event loop can't both take the last slot.
            now = self._clock()
            wait = self._wait_time(now, cost)
            if wait <= 0:
                self._calls.append((now, cost))
                return
            if wait > self._max_wait:
                raise QuotaUsedUp(
                    f"{self._name}: quota used up, next call allowed in {wait:.0f} s"
                )
            logger.warning("%s: rate limited, waiting %.1f s", self._name, wait)
            await self._sleep(wait)

    def _wait_time(self, now: float, cost: float) -> float:
        while self._calls and self._calls[0][0] <= now - self._longest_period:
            self._calls.popleft()
        wait = 0.0
        for limit in self._limits:
            in_window = [(t, c) for t, c in self._calls if t > now - limit.period]
            excess = sum(c for _, c in in_window) + cost - limit.max_calls
            if excess <= 0:
                continue
            # Wait until enough of the oldest calls have left the window.
            freed = 0.0
            for t, c in in_window:
                freed += c
                if freed >= excess:
                    wait = max(wait, t + limit.period - now)
                    break
        return wait


class TokenBucketRateLimiter:
    """Delays calls so none of the given limits is exceeded, the way Groq counts.

    Each limit is a bucket that holds up to `max_calls` (or that much cost)
    and refills steadily at `max_calls / period` per second. A call takes its
    cost from every bucket, first waiting for them to refill if it has to.
    Groq's `x-ratelimit-reset-*` headers show its own limits refill like this,
    so after a burst each call waits a few seconds, instead of everything
    stalling until the whole window has moved on, as with
    `SlidingWindowRateLimiter`.

    Share one instance between everything that uses the same API key and
    model. Buckets start full, and only count calls made by this process.
    """

    def __init__(
        self,
        name: str,
        limits: Sequence[RateLimit],
        max_wait: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._name = name
        self._limits = limits
        self._max_wait = max_wait
        self._clock = clock
        self._sleep = sleep
        self._levels = [float(limit.max_calls) for limit in limits]
        self._updated = clock()

    async def acquire(self, cost: float = 1) -> None:
        """Wait until every bucket holds `cost`, then take it.

        Raises `RateLimitExceeded` instead of waiting more than `max_wait`
        seconds (for example when a daily quota is used up), or straight away
        if `cost` is more than a bucket can hold.
        """
        _check_cost(self._name, self._limits, cost)
        while True:
            # No await between checking and taking, so concurrent callers on
            # the same event loop can't both take what's left in a bucket.
            self._refill()
            wait = max(
                (cost - level) * limit.period / limit.max_calls
                for limit, level in zip(self._limits, self._levels, strict=True)
            )
            if wait <= 1e-9:
                self._levels = [level - cost for level in self._levels]
                return
            if wait > self._max_wait:
                raise QuotaUsedUp(
                    f"{self._name}: quota used up, next call allowed in {wait:.0f} s"
                )
            logger.warning("%s: rate limited, waiting %.1f s", self._name, wait)
            await self._sleep(wait)

    def refund(self, cost: float) -> None:
        """Give back `cost` taken earlier that the call didn't use.

        A call takes its estimated cost up front, and gives back the part the
        provider didn't count once it knows (such as cached prompt tokens,
        which Groq leaves out of its limits). Buckets never go over full.
        """
        if cost <= 0:
            return
        self._refill()
        self._levels = [
            min(float(limit.max_calls), level + cost)
            for limit, level in zip(self._limits, self._levels, strict=True)
        ]

    def _refill(self) -> None:
        now = self._clock()
        elapsed, self._updated = now - self._updated, now
        self._levels = [
            min(
                float(limit.max_calls), level + elapsed * limit.max_calls / limit.period
            )
            for limit, level in zip(self._limits, self._levels, strict=True)
        ]
