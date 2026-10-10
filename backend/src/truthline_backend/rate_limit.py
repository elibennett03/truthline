"""Client-side rate limiting, so we stay under paid-API quotas."""

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable, Sequence
from typing import NamedTuple

logger = logging.getLogger(__name__)


class RateLimit(NamedTuple):
    """At most `max_calls` calls in any `period` seconds."""

    max_calls: int
    period: float


class RateLimitExceeded(RuntimeError):
    """Raised when a call would have to wait longer than allowed."""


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
        self._calls: deque[float] = deque()

    async def acquire(self) -> None:
        """Wait until a call is allowed, then record it.

        Raises `RateLimitExceeded` instead of waiting more than `max_wait`
        seconds (for example when a daily quota is used up).
        """
        while True:
            # No await between checking and recording, so concurrent callers
            # on the same event loop can't both take the last slot.
            now = self._clock()
            wait = self._wait_time(now)
            if wait <= 0:
                self._calls.append(now)
                return
            if wait > self._max_wait:
                raise RateLimitExceeded(
                    f"{self._name}: quota used up, next call allowed in {wait:.0f} s"
                )
            logger.warning("%s: rate limited, waiting %.1f s", self._name, wait)
            await self._sleep(wait)

    def _wait_time(self, now: float) -> float:
        while self._calls and self._calls[0] <= now - self._longest_period:
            self._calls.popleft()
        wait = 0.0
        for limit in self._limits:
            in_window = [t for t in self._calls if t > now - limit.period]
            if len(in_window) >= limit.max_calls:
                # The call that has to drop out of the window first.
                oldest = in_window[len(in_window) - limit.max_calls]
                wait = max(wait, oldest + limit.period - now)
        return wait
