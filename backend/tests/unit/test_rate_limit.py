from medvision.infrastructure.rate_limit import SlidingWindowRateLimiter


def test_allows_requests_up_to_the_limit_within_the_window() -> None:
    clock = {"now": 0.0}
    limiter = SlidingWindowRateLimiter(limit=3)
    tick = lambda: clock["now"]  # noqa: E731

    assert limiter.allow("client", tick) is True
    assert limiter.allow("client", tick) is True
    assert limiter.allow("client", tick) is True
    assert limiter.allow("client", tick) is False


def test_window_slides_and_capacity_returns() -> None:
    clock = {"now": 0.0}
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60)
    tick = lambda: clock["now"]  # noqa: E731

    assert limiter.allow("client", tick) is True
    assert limiter.allow("client", tick) is True
    assert limiter.allow("client", tick) is False

    clock["now"] = 61.0
    assert limiter.allow("client", tick) is True


def test_clients_are_tracked_independently() -> None:
    limiter = SlidingWindowRateLimiter(limit=1)
    assert limiter.allow("a", lambda: 0.0) is True
    assert limiter.allow("b", lambda: 0.0) is True
    assert limiter.allow("a", lambda: 0.0) is False


def test_stale_client_buckets_are_pruned() -> None:
    clock = {"now": 0.0}
    limiter = SlidingWindowRateLimiter(limit=1, window_seconds=10.0)
    tick = lambda: clock["now"]  # noqa: E731

    assert limiter.allow("old-client", tick) is True
    clock["now"] = 15.0
    assert limiter.allow("new-client", tick) is True
    assert "old-client" not in limiter._events
