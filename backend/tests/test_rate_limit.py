import asyncio

import pytest

from truthline_backend.rate_limit import (
    RateLimit,
    RateLimitExceeded,
    SlidingWindowRateLimiter,
)


class FakeClock:
    """Time that only moves when the limiter sleeps."""

    def __init__(self) -> None:
        self.now = 1_000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def limiter(
    clock: FakeClock, *limits: RateLimit, max_wait: float = 60.0
) -> SlidingWindowRateLimiter:
    return SlidingWindowRateLimiter(
        "test", limits, max_wait=max_wait, clock=clock, sleep=clock.sleep
    )


def acquire_times(rate_limiter: SlidingWindowRateLimiter, clock: FakeClock, n: int):
    async def run() -> list[float]:
        times = []
        for _ in range(n):
            await rate_limiter.acquire()
            times.append(clock.now)
        return times

    return asyncio.run(run())


def test_calls_under_the_limit_do_not_wait():
    clock = FakeClock()

    acquire_times(limiter(clock, RateLimit(3, 60)), clock, 3)

    assert clock.sleeps == []


def test_waits_until_the_oldest_call_leaves_the_window():
    clock = FakeClock()

    times = acquire_times(limiter(clock, RateLimit(2, 60)), clock, 3)

    assert times == [1_000.0, 1_000.0, 1_060.0]
    assert clock.sleeps == [60.0]


def test_strictest_of_several_limits_wins():
    clock = FakeClock()
    rate_limiter = limiter(clock, RateLimit(10, 60), RateLimit(2, 30))

    times = acquire_times(rate_limiter, clock, 3)

    assert times[-1] == 1_030.0


def test_raises_instead_of_waiting_longer_than_max_wait():
    clock = FakeClock()
    rate_limiter = limiter(clock, RateLimit(1, 24 * 60 * 60), max_wait=60)
    acquire_times(rate_limiter, clock, 1)

    with pytest.raises(RateLimitExceeded, match="quota used up"):
        acquire_times(rate_limiter, clock, 1)
    assert clock.sleeps == []


def test_concurrent_callers_cannot_share_the_last_slot():
    clock = FakeClock()
    rate_limiter = limiter(clock, RateLimit(1, 60))

    async def run() -> None:
        await asyncio.gather(rate_limiter.acquire(), rate_limiter.acquire())

    asyncio.run(run())

    assert clock.sleeps == [60.0]
