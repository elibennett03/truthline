import asyncio

import pytest

from truthline_backend.rate_limit import (
    QuotaUsedUp,
    RateLimit,
    RateLimitExceeded,
    SlidingWindowRateLimiter,
    TokenBucketRateLimiter,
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


def bucket(
    clock: FakeClock, *limits: RateLimit, max_wait: float = 60.0
) -> TokenBucketRateLimiter:
    return TokenBucketRateLimiter(
        "test", limits, max_wait=max_wait, clock=clock, sleep=clock.sleep
    )


def acquire_times(rate_limiter, clock: FakeClock, n: int):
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


def test_costs_count_towards_the_limit_instead_of_calls():
    clock = FakeClock()
    rate_limiter = limiter(clock, RateLimit(100, 60))

    async def run() -> None:
        await rate_limiter.acquire(cost=60)
        await rate_limiter.acquire(cost=30)
        await rate_limiter.acquire(cost=30)

    asyncio.run(run())

    assert clock.sleeps == [60.0]


def test_waits_only_until_enough_cost_has_left_the_window():
    clock = FakeClock()
    rate_limiter = limiter(clock, RateLimit(100, 60))

    async def run() -> None:
        await rate_limiter.acquire(cost=40)
        clock.now += 10
        await rate_limiter.acquire(cost=50)
        # Fits once the first call (40) leaves the window, 50 s from now.
        await rate_limiter.acquire(cost=40)

    asyncio.run(run())

    assert clock.sleeps == [50.0]


def test_a_call_costing_more_than_a_limit_raises_straight_away():
    clock = FakeClock()
    rate_limiter = limiter(clock, RateLimit(100, 60))

    with pytest.raises(RateLimitExceeded, match="over the limit"):
        asyncio.run(rate_limiter.acquire(cost=101))
    assert clock.sleeps == []


def test_bucket_lets_a_burst_through_up_to_the_limit():
    clock = FakeClock()

    acquire_times(bucket(clock, RateLimit(3, 60)), clock, 3)

    assert clock.sleeps == []


def test_bucket_refills_steadily_so_the_next_call_only_waits_briefly():
    clock = FakeClock()

    times = acquire_times(bucket(clock, RateLimit(60, 60)), clock, 61)

    # A sliding window would wait 60 s; the bucket refills a call a second.
    assert clock.sleeps == [pytest.approx(1.0)]
    assert times[-1] == pytest.approx(1_001.0)


def test_bucket_waits_until_enough_has_refilled_for_the_cost():
    clock = FakeClock()
    tokens = bucket(clock, RateLimit(8_000, 60))

    async def run() -> None:
        await tokens.acquire(cost=8_000)
        await tokens.acquire(cost=800)

    asyncio.run(run())

    assert clock.sleeps == [pytest.approx(6.0)]


def test_bucket_strictest_of_several_limits_wins():
    clock = FakeClock()
    rate_limiter = bucket(clock, RateLimit(10, 60), RateLimit(2, 30))

    times = acquire_times(rate_limiter, clock, 3)

    # The second bucket refills one call every 15 s.
    assert times[-1] == pytest.approx(1_015.0)


def test_bucket_raises_instead_of_waiting_longer_than_max_wait():
    clock = FakeClock()
    daily = bucket(clock, RateLimit(1, 24 * 60 * 60), max_wait=60)
    acquire_times(daily, clock, 1)

    with pytest.raises(RateLimitExceeded, match="quota used up"):
        acquire_times(daily, clock, 1)
    assert clock.sleeps == []


def test_bucket_call_costing_more_than_it_holds_raises_straight_away():
    clock = FakeClock()

    with pytest.raises(RateLimitExceeded, match="over the limit"):
        asyncio.run(bucket(clock, RateLimit(100, 60)).acquire(cost=101))
    assert clock.sleeps == []


def test_bucket_concurrent_callers_cannot_share_what_is_left():
    clock = FakeClock()
    rate_limiter = bucket(clock, RateLimit(1, 60))

    async def run() -> None:
        await asyncio.gather(rate_limiter.acquire(), rate_limiter.acquire())

    asyncio.run(run())

    assert clock.sleeps == [pytest.approx(60.0)]


@pytest.mark.parametrize("make_limiter", [limiter, bucket])
def test_only_a_long_wait_counts_as_a_used_up_quota(make_limiter):
    clock = FakeClock()
    rate_limiter = make_limiter(clock, RateLimit(1, 24 * 60 * 60), max_wait=60)
    acquire_times(rate_limiter, clock, 1)

    with pytest.raises(QuotaUsedUp):
        acquire_times(rate_limiter, clock, 1)

    too_small = make_limiter(FakeClock(), RateLimit(1, 60))
    with pytest.raises(RateLimitExceeded) as raised:
        asyncio.run(too_small.acquire(cost=2))
    assert not isinstance(raised.value, QuotaUsedUp)


def test_bucket_refund_gives_back_unused_cost_at_once():
    clock = FakeClock()
    limiter = bucket(clock, RateLimit(100, 60))
    asyncio.run(limiter.acquire(cost=100))

    limiter.refund(60)
    asyncio.run(limiter.acquire(cost=60))

    # Without the refund this call would have waited 36 s for 60 to refill.
    assert clock.sleeps == []


def test_bucket_refund_never_overfills_and_ignores_nothing_to_give_back():
    clock = FakeClock()
    limiter = bucket(clock, RateLimit(100, 60))

    limiter.refund(500)
    limiter.refund(-20)
    acquire_times(limiter, clock, 1)
    asyncio.run(limiter.acquire(cost=100))

    assert clock.sleeps == [pytest.approx(0.6)]
